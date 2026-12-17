# Despliegue académico de Abuelito

Esta carpeta instala una variante económica y separada del pipeline EKS: una EC2 `t4g.medium`, PostgreSQL RDS `db.t4g.micro` en una sola AZ, una Elastic IP y HTTPS automático con Caddy. Acepta interrupciones y no cambia ni destruye los recursos del pipeline robusto. La instancia y la base son recursos nuevos.

## Antes de crear recursos

- AWS CLI autenticado en la cuenta `455982475279`, región `us-east-1`.
- Terraform 1.10 o superior y Docker Desktop con Buildx.
- El bucket de estado ya existente `abuelito-eks-tfstate-455982475279-us-east-1`.
- En Cloudflare, acceso DNS para `miguelinfra.com`.

El dominio predeterminado es `dev.miguelinfra.com`. Puedes cambiarlo con `-var='app_domain=tu-subdominio.miguelinfra.com'`.

## Crear y revisar la infraestructura

Desde la raíz del repositorio:

```bash
cd deploy/academic
terraform init
terraform fmt -check
terraform validate
terraform plan -out=academic.tfplan
```

Revisa el plan: debe crear solo los recursos `abuelito-academic` y el repositorio ECR `abuelito-academic-web`. No continúes si el plan propone destruir, reemplazar o modificar infraestructura existente. Después de revisar:

```bash
terraform apply academic.tfplan
terraform output
```

## Apuntar el dominio

En Cloudflare crea/actualiza un registro `A` para `dev` con el valor de `app_ipv4`. Déjalo en **DNS only** para que Caddy obtenga el certificado HTTPS. Espera a que se propague el DNS y termine el bootstrap de la instancia.

## Construir y publicar la app

Desde la raíz del repositorio, tras confirmar que el DNS resuelve a la IP de Terraform:

```bash
bash deploy/academic/deploy.sh
```

El script compila localmente imágenes ARM64, las publica con tags inmutables en ECR, aplica migraciones de Prisma por SSM y actualiza la app. Comprueba luego `terraform output -raw app_url`.

## Costos, datos y pagos

Como referencia, estima aproximadamente US$40–55 al mes, más transferencia, logs y snapshots; AWS cobra por hora o por uso y el importe real depende de la región y consumo. RDS conserva un snapshot final al destruirse. La app inicia con una base nueva, así que los productos/pedidos de la base local no se copian automáticamente.

Esta variante no incluye alta disponibilidad, balanceador, NAT Gateway ni backups multi-AZ. El código de Mercado Pago debe seguir usando el entorno de prueba hasta que se configure y valide de forma independiente el flujo de producción. No pegues tokens en la terminal ni los guardes en Git.

## Retirar los recursos

No ejecutes `terraform destroy` hasta decidir qué hacer con los datos. RDS intentará guardar el snapshot configurado en `db_final_snapshot_identifier`; conserva también el snapshot y las imágenes ECR que necesites. ECR tiene `force_delete = false`, así que primero hay que vaciar su repositorio si se quiere eliminarlo.
