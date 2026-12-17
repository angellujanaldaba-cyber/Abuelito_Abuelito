#!/usr/bin/env python3
"""Plan privado en S3; apply solo del plan guardado y del mismo commit."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)

def required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit("Falta configurar " + name)
    return value

def validate_plan_metadata(metadata, commit, plan_run, digest, expected_type):
    expected = {"schema": 1, "account": "455982475279", "region": "us-east-1",
                "state_key": "abuelito/dev/terraform.tfstate", "commit": commit,
                "run_id": plan_run, "operation": expected_type, "sha256": digest}
    if expected_type not in ("plan", "plan-destroy") or any(metadata.get(k) != v for k, v in expected.items()):
        raise ValueError("Identidad, destino, tipo o integridad de plan invalida")
    return metadata

def main():
    operation = required("OPERATION")
    if operation not in ("plan", "plan-destroy", "apply-plan"):
        raise SystemExit("Operacion invalida")
    bucket = required("TF_STATE_BUCKET")
    if bucket != "abuelito-eks-tfstate-455982475279-us-east-1":
        raise SystemExit("Bucket invalido")
    commit = required("GITHUB_SHA")
    run_id = required("GITHUB_RUN_ID")
    if not re.fullmatch(r"[a-f0-9]{40}", commit) or not run_id.isdigit():
        raise SystemExit("Identidad de ejecucion invalida")
    account = subprocess.check_output(["aws", "sts", "get-caller-identity",
                                       "--query", "Account", "--output", "text"], text=True).strip()
    if account != "455982475279":
        raise SystemExit("Cuenta AWS inesperada")
    networks = json.loads(required("TF_VAR_admin_cidrs"))
    if not isinstance(networks, list) or not networks:
        raise SystemExit("Configura CIDRs administrativos")
    for value in networks:
        network = ipaddress.ip_network(value)
        if network.version != 4 or network.prefixlen < 24:
            raise SystemExit("CIDR administrativo demasiado amplio")
    required("TF_VAR_admin_principal_arn")
    if os.environ.get("AWS_REGION") != "us-east-1":
        raise SystemExit("Region inesperada")
    if required("TF_VAR_acm_certificate_arn") != "arn:aws:acm:us-east-1:455982475279:certificate/552e84af-4d44-4367-8424-3eb8c9934557":
        raise SystemExit("Actualizar ACM_CERTIFICATE_ARN en dev-plan y dev-infrastructure")
    if not os.environ.get("TF_VAR_ci_deploy_role_arn"):
        os.environ.pop("TF_VAR_ci_deploy_role_arn", None)
    if os.environ.get("TF_WORKSPACE", "default") not in ("", "default"):
        raise SystemExit("Este flujo solo administra el workspace default")
    os.environ["TF_IN_AUTOMATION"] = "1"
    tf = ["terraform", "-chdir=deploy/terraform"]
    run(tf + ["init", "-input=false", "-reconfigure",
              "-backend-config=bucket=" + bucket,
              "-backend-config=key=abuelito/dev/terraform.tfstate",
              "-backend-config=region=us-east-1", "-backend-config=encrypt=true",
              "-backend-config=use_lockfile=true", "-backend-config=workspace_key_prefix=abuelito/dev/workspaces"])
    run(tf + ["validate", "-no-color"])
    outputs = json.loads(subprocess.check_output(tf + ["output", "-json"]))
    alb_dns = outputs.get("cloudflare_cname_target", {}).get("value", "")
    if alb_dns and not re.fullmatch(r"abuelito-eks-[a-z0-9-]+\.us-east-1\.elb\.amazonaws\.com", alb_dns):
        raise SystemExit("Destino ALB inesperado")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as file:
            file.write("alb_dns=" + alb_dns + "\n")
    with tempfile.TemporaryDirectory(prefix="abuelito-plan-") as temporary:
        directory = Path(temporary)
        binary = directory / "plan.tfplan"
        metadata_path = directory / "plan.json"
        if operation.startswith("plan"):
            args = tf + ["plan", "-input=false", "-lock-timeout=120s",
                         "-out=" + str(binary), "-no-color"]
            if operation == "plan-destroy":
                args.append("-destroy")
            run(args)
            metadata = {"schema": 1, "account": "455982475279", "region": "us-east-1",
                        "state_key": "abuelito/dev/terraform.tfstate", "commit": commit, "run_id": run_id, "operation": operation,
                        "sha256": hashlib.sha256(binary.read_bytes()).hexdigest()}
            metadata_path.write_text(json.dumps(metadata))
            prefix = "s3://" + bucket + "/plans/dev/" + run_id + "/" + commit + "/"
            for file in (binary, metadata_path):
                run(["aws", "s3", "cp", str(file), prefix + file.name, "--sse", "AES256"])
            print("Plan privado guardado. Revisar este run antes de aplicar.")
        else:
            plan_run = required("PLAN_RUN_ID")
            if not plan_run.isdigit():
                raise SystemExit("PLAN_RUN_ID invalido")
            if required("CONFIRMATION") != "APPLY " + plan_run:
                raise SystemExit("Confirmacion requerida: APPLY seguido del ID del plan")
            prefix = "s3://" + bucket + "/plans/dev/" + plan_run + "/" + commit + "/"
            for file in (binary, metadata_path):
                run(["aws", "s3", "cp", prefix + file.name, str(file)])
            metadata = json.loads(metadata_path.read_text())
            validate_plan_metadata(metadata, commit, plan_run, hashlib.sha256(binary.read_bytes()).hexdigest(),
                                   os.environ.get("EXPECTED_PLAN_TYPE") or "plan")
            run(tf + ["apply", "-input=false", "-no-color", str(binary)])
            if metadata["operation"] == "plan-destroy":
                # El addon puede crear este grupo fuera del state de Terraform.
                groups = json.loads(subprocess.check_output(["aws", "logs", "describe-log-groups",
                    "--log-group-name-prefix", "/aws/containerinsights/abuelito-eks/performance",
                    "--region", "us-east-1"]))["logGroups"]
                if any(g["logGroupName"] == "/aws/containerinsights/abuelito-eks/performance" for g in groups):
                    run(["aws", "logs", "delete-log-group", "--log-group-name",
                         "/aws/containerinsights/abuelito-eks/performance", "--region", "us-east-1"])

if __name__ == "__main__":
    main()
