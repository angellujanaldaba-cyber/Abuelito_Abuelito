"""Sólo para el backend académico existente."""
import ipaddress
import json
import os
import re
import subprocess
import tempfile
import time
from urllib.request import Request, urlopen

DB = "abuelito-academic-db"
DOMAIN = "dev.miguelinfra.com"
KEEP = {"aws_ecr_repository.app", "aws_ecr_lifecycle_policy.app"}
DATABASE = "aws_db_instance.app"
FINAL = r"abuelito-academic-final-[0-9]+(?:-[0-9]+)?"

ALLOWED = {
    "aws_db_instance.app",
    "aws_db_subnet_group.app",
    "aws_ecr_lifecycle_policy.app",
    "aws_ecr_repository.app",
    "aws_eip.app",
    "aws_iam_instance_profile.app",
    "aws_iam_role.instance",
    "aws_iam_role_policy.payments",
    "aws_iam_role_policy.runtime",
    "aws_iam_role_policy_attachment.ssm",
    "aws_instance.app",
    "aws_internet_gateway.main",
    "aws_route.internet",
    "aws_route_table.private",
    "aws_route_table.public",
    "aws_route_table_association.private",
    "aws_route_table_association.public",
    "aws_secretsmanager_secret.application_database",
    "aws_security_group.app",
    "aws_security_group.database",
    "aws_subnet.private",
    "aws_subnet.public",
    "aws_vpc.main",
    "aws_vpc_security_group_egress_rule.app_all",
    "aws_vpc_security_group_egress_rule.database_all",
    "aws_vpc_security_group_ingress_rule.http",
    "aws_vpc_security_group_ingress_rule.https",
    "aws_vpc_security_group_ingress_rule.postgres_from_app",
}

def require(ok, message):
    if not ok:
        raise SystemExit(message)

def read(*args):
    return subprocess.check_output(args, text=True).strip()

def aws(*args):
    return json.loads(read("aws", *args, "--output", "json"))

def snapshots():
    return {s["DBSnapshotIdentifier"]: s for s in aws(
        "rds", "describe-db-snapshots", "--snapshot-type", "manual"
    )["DBSnapshots"] if s["DBInstanceIdentifier"] == DB}

def restore(items):
    matches = [s for name, s in items.items() if re.fullmatch(FINAL, name)]
    require(matches, "Falta el snapshot final. Se cancela para evitar una base vacía.")
    last = max(matches, key=lambda s: s.get("SnapshotCreateTime", ""))
    require(all(s["Status"] == "available" for s in matches)
            and last["Encrypted"] and last["Engine"] == "postgres",
            "Revisa los respaldos finales antes de restaurar.")
    return last["DBSnapshotIdentifier"]

def guard(plan, deleting, expected):
    removed = set()
    for r in plan.get("resource_changes", []):
        if r["mode"] != "managed":
            continue
        actions = r["change"]["actions"]
        addr = r["address"]
        require(addr.split("[")[0] in ALLOWED, "Recurso inesperado: " + addr)
        if deleting:
            require(actions == ["no-op"] or (actions == ["delete"] and addr in expected),
                    "Cambio fuera del retiro autorizado: " + addr)
            if actions == ["delete"]:
                removed.add(addr)
        else:
            require("delete" not in actions, "Reemplazo bloqueado: " + addr)
    if deleting:
        require(removed == expected, "El plan no coincide con los recursos esperados.")

def dns(ip, action):
    zone = os.environ.get("CLOUDFLARE_ZONE_ID", "")
    token = os.environ.get("CLOUDFLARE_API_TOKEN", "")
    require(re.fullmatch("[a-f0-9]{32}", zone) and token, "Configura Cloudflare en academic.")
    def call(method, suffix, data=None):
        req = Request("https://api.cloudflare.com/client/v4/zones/" + zone + "/dns_records" + suffix,
                      method=method, data=json.dumps(data).encode() if data else None,
                      headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        with urlopen(req, timeout=30) as response:
            doc = json.load(response)
        require(doc["success"], "Cloudflare rechazó la solicitud.")
        return doc["result"]
    records = [r for r in call("GET", "?name=" + DOMAIN) if r["type"] in ("A","AAAA","CNAME")]
    require(not records or (len(records) == 1 and records[0]["name"] == DOMAIN
            and records[0]["type"] == "A" and records[0]["content"] == ip
            and not records[0]["proxied"]), "DNS ocupado por otro destino. Revisa Cloudflare.")
    if action == "remove" and records:
        call("DELETE", "/" + records[0]["id"])
        time.sleep(max(300, records[0]["ttl"]))
    if action == "publish" and not records:
        require(ipaddress.IPv4Address(ip).is_global, "IP inválida")
        call("POST", "", dict(type="A", name=DOMAIN, content=ip, ttl=60, proxied=False))

def deploy():
    instance = read("terraform","output","-raw","instance_id")
    for _ in range(60):
        info = aws("ssm","describe-instance-information","--filters","Key=InstanceIds,Values="+instance)
        if any(i["PingStatus"] == "Online" for i in info["InstanceInformationList"]):
            break
        time.sleep(10)
    else:
        raise SystemExit("EC2 aún no responde por SSM.")
    subprocess.run(["bash","deploy.sh"], check=True)
    ip = read("terraform","output","-raw","app_ipv4")
    dns(ip, "publish")
    subprocess.run(["curl","-fsS","--retry","30","--retry-delay","10","--retry-all-errors",
                    "--max-time","10","-o","/dev/null","https://"+DOMAIN+"/api/health"], check=True)

def main():
    op = os.environ["OP"]
    require(op in ("plan","plan-destroy","crear","destruir"), "Operación inválida")
    deleting = op in ("plan-destroy","destruir")
    require(aws("sts","get-caller-identity")["Account"] == "455982475279"
            and read("terraform","workspace","show") == "default", "Cuenta o workspace incorrecto")
    state = json.loads(read("terraform","show","-json"))
    resources = {r["address"]:r["values"] for r in state["values"]["root_module"]["resources"]
                 if r["mode"] == "managed"}
    require(KEEP <= resources.keys() and resources["aws_ecr_repository.app"]["name"]
            == "abuelito-academic-web", "No se reconoció el estado académico.")
    expected = set(resources) - KEEP
    require(all(a.split("[")[0] in ALLOWED for a in resources), "Estado ajeno al laboratorio.")
    db = resources.get(DATABASE)
    ip = resources.get("aws_eip.app",{}).get("public_ip")
    items = snapshots()
    if db:
        final = db["final_snapshot_identifier"]
        require(db["identifier"] == DB and not db["skip_final_snapshot"]
                and re.fullmatch(FINAL, final) and final not in items, "Revisa el snapshot final de RDS.")
        source = db.get("snapshot_identifier")
    else:
        require(not deleting, "No hay RDS en el estado. Revisa si el retiro ya terminó.")
        final = "abuelito-academic-final-" + os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"]
        source = restore(items)
        print("Restaurando desde", source, flush=True)
    os.environ["TF_VAR_db_final_snapshot_identifier"] = final
    if source:
        os.environ["TF_VAR_restore_snapshot"] = source
    if not deleting:
        aws("secretsmanager","describe-secret","--secret-id","abuelito/academic/mercadopago")
    with tempfile.TemporaryDirectory() as tmp:
        path = tmp + "/plan"
        args = ["terraform","plan","-lock-timeout=5m","-out="+path]
        if deleting:
            args += ["-destroy"] + ["-target="+a for a in sorted(expected)]
        subprocess.run(args,check=True)
        plan = json.loads(read("terraform","show","-json",path))
        guard(plan,deleting,expected)
        if op.startswith("plan"):
            return
        dns(ip,"check")
        if deleting:
            require(ip and resources.get("aws_instance.app",{}).get("id"), "Revisa el estado parcial.")
            dns(ip,"remove")
        subprocess.run(["terraform","apply","-lock-timeout=5m",path],check=True)
    if deleting:
        require(snapshots().get(final,{}).get("Status") == "available", "Verifica el snapshot en RDS.")
        print("Snapshot final disponible",final)
    else:
        deploy()

if __name__ == "__main__":
    main()
