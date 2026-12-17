import getpass
import json
import os
import re
import subprocess
import sys
import urllib.request

os.environ["AWS_PAGER"] = ""
def aws(*args, body=None):
    return subprocess.check_output(["aws", "--region", "us-east-1", *args],
                                   text=True, input=body).strip()

if not sys.stdin.isatty() or aws("sts","get-caller-identity","--query","Account","--output","text") != "455982475279":
    sys.exit("Usa una terminal y la cuenta AWS del despliegue académico.")
import urllib.error
import warnings

warnings.simplefilter("error", getpass.GetPassWarning)

def leer(etiqueta):
    while True:
        valor = getpass.getpass(etiqueta + " (oculto): ").strip()
        if not valor:
            print("Campo vacío. Pega el valor y presiona Enter.")
        elif not re.fullmatch(r"[!-~]+", valor) or "*" in valor or "..." in valor or valor.startswith(("'", '"', "http:", "https:")):
            print("Copia el valor completo con el botón de copiar, sin comillas, espacios ni máscaras.")
        else:
            return valor

while True:
    token = leer("Access Token de producción")
    if token.upper().startswith(("TEST-", "TEST_")):
        print("El token parece de prueba. Selecciona Producción.")
        continue
    req = urllib.request.Request("https://api.mercadopago.com/users/me",headers={"Authorization":"Bearer "+token})
    try:
        with urllib.request.urlopen(req,timeout=12) as response:
            seller = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code in (401,403):
            print("Mercado Pago rechazó el acceso. Copia el Access Token de producción, no la Public Key. Ctrl+C para salir.")
            continue
        sys.exit(f"Mercado Pago respondió HTTP {error.code}. No se guardó nada.")
    except (urllib.error.URLError, TimeoutError, ValueError):
        sys.exit("No se pudo consultar la cuenta en Mercado Pago. No se guardó nada.")
    if seller.get("site_id") != "MLM" or "test_user" in (seller.get("tags") or []) or not str(seller.get("id","")).isdigit():
        sys.exit("Revisa el vendedor de producción de México. No se guardó nada.")
    break
print("Mercado Pago reconoció el token. Vendedor", seller["id"])
while True:
    secret = leer("Firma secreta de Webhooks de producción")
    if secret != token and not secret.startswith(("APP_USR-", "TEST-", "ts=", "v1=")):
        break
    print("Ese valor parece otra credencial. Copia la firma secreta de Webhooks.")
print("La firma solo podrá comprobarse al recibir una notificación firmada.")
if input("Vendedor "+str(seller["id"])+". Si corresponde a tu tienda, escribe GUARDAR: ") != "GUARDAR":
    sys.exit("Cancelado antes de guardar.")
data=json.dumps(dict(MP_ACCESS_TOKEN=token,MP_WEBHOOK_SECRET=secret,MP_SELLER_ID=str(seller["id"])))
arn=aws("secretsmanager","create-secret","--name","abuelito/academic/mercadopago","--secret-string","file:///dev/stdin","--query","ARN","--output","text",body=data)
policy={"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"secretsmanager:GetSecretValue","Resource":arn}]}
aws("iam","put-role-policy","--role-name","abuelito-academic-ec2","--policy-name","abuelito-academic-mp-read","--policy-document",json.dumps(policy))
print("Secreto creado y permiso de lectura configurado. Falta desplegar.")
