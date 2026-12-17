# Operación de la tienda académica

Este workflow manual opera sobre la tienda pública con pagos reales. Usa el estado S3 académico actual. No sirve para arrancar desde una cuenta vacía. El entorno de EKS comparte dominio y grupo de concurrencia. Nunca publiques ambos a la vez.

## Preparación única

1. En GitHub, Settings → Environments, crea `academic`. En Deployment branches selecciona únicamente la rama `main` y protege esa rama contra cambios no revisados. Si está disponible configura un revisor. El rol confía en el environment, así que restringe las ramas antes de instalarlo. El rol tiene permisos de red amplios en us-east-1, permite ejecutar comandos en la instancia y acceso indirecto a secretos. Revisa ci-stack.yml antes de activarlo.
2. En ese entorno configura la variable CLOUDFLARE_ZONE_ID y el secreto CLOUDFLARE_API_TOKEN con DNS Edit limitado a miguelinfra.com. El registro dev debe ser A, DNS only y coincidir con la Elastic IP actual, o estar ausente. El workflow nunca sustituye un CNAME de EKS. Mercado Pago permanece en Secrets Manager.
3. En la raíz del repositorio comprueba la cuenta y prepara el rol permanente con el proveedor OIDC ya existente. Revisa el change set de CloudFormation antes de ejecutarlo.

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = 455982475279 &&
aws cloudformation deploy --region us-east-1 --stack-name abuelito-academic-ci \
  --template-file deploy/academic/ci-stack.yml --capabilities CAPABILITY_NAMED_IAM \
  --no-execute-changeset
```

Ejecuta el cambio revisado en CloudFormation y espera CREATE_COMPLETE. Conserva el stack mientras exista el rol de EC2.

4. Revisa y publica en main el workflow, deploy/academic con su archivo .terraform.lock.hcl, la app actual, migraciones, Dockerfile y dependencias. Revisa `git status --short` y `git diff --cached`. Excluye credenciales, planes y estados. Los archivos nuevos de la tienda aún sin commit son necesarios para que el runner construya la misma app.

## Uso

En Actions → Abuelito académico AWS → Run workflow elige main. Empieza con plan-destroy para revisar el alcance del retiro sin aplicarlo. Con plan puedes revisar la creación o cambios. Un reemplazo por cambio de AMI o plantilla de arranque bloquea crear y requiere revisión. Cada ejecución genera un plan nuevo y aplica únicamente su propio archivo tras verificarlo. El plan de otro run es informativo.

- destruir requiere DESTRUIR ABUELITO. Confirma antes que no hay pagos pendientes y guarda una copia adicional si necesitas garantizar la recuperación. Se retira el A y se espera su TTL antes de liberar la IP. Terraform apunta a los recursos académicos salvo ECR y su política. RDS crea el snapshot final durante el borrado. Verifica su disponibilidad. La tienda y el webhook quedan fuera de servicio.
- crear requiere CREAR ABUELITO. Si ya se retiró RDS se usa el snapshot final disponible más reciente de la base académica. El arranque regenera la contraseña de aplicación. Se publican imágenes ARM64, se migran tablas, se despliega por SSM y se comprueba HTTPS. Verifica después los pedidos existentes, incluida la orden 2, sin repetir el cobro.

Ante un fallo parcial revisa el estado remoto, CloudFormation, SSM, el snapshot y DNS antes de reintentar. Si falla tras retirar DNS y la instancia sigue sana, restaura únicamente el A verificado. No ejecutes destroy manual ni fuerces el desbloqueo. El pipeline no reconstruye automáticamente un retiro parcial. Conserva S3, ECR, el secreto de pagos, logs y snapshots, que pueden seguir generando cargos. Nunca borres el último respaldo recuperable.
