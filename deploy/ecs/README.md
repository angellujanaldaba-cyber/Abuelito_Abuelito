# Ciclos manuales de Abuelito dev

El repositorio de la aplicación concentra los tres workflows para usar el mismo bloqueo de GitHub Actions, lifecycle-dev, en main. El parche aparte de abuelito-infra retira el despliegue automático antiguo. El archivo histórico de ECS en docs permanece archivado.

| Archivo | Motor | Crear | Destruir |
|---|---|---|---|
| academic.yml | Terraform y EC2 | CREAR ABUELITO | DESTRUIR ABUELITO |
| eks.yml | Terraform y EKS | DEPLOY dev | DESTROY dev |
| ecs.yml | CDK Python y Fargate | CREAR ECS | DESTRUIR ECS |

Todos tienen plan, plan-destroy, crear y destruir. Usar un solo motor a la vez en dev.miguelinfra.com. El bloqueo dura mientras corre el flujo. No impide que alguien use otro repositorio o la consola. Si existe un registro ajeno, detenerse y verificar el origen antes de retirar nada. No tocar el dominio raíz ni ingles. Mantener apagadas las variantes que no se usen.

## Preparación por un operador, una vez

1. Usar GitHub CLI autenticada como propietario y AWS en 455982475279, us-east-1. Revisar los cambios locales y publicar los dos parches por separado. El primer cambio en abuelito-infra debe incluir la retirada del disparador push. Revisar también el rol histórico github-actions-abuelito-infra con AdministratorAccess y retirar su confianza cuando se compruebe que nadie más depende de él. El parche no cambia ese rol.
2. En el repositorio de la app ejecutar los comandos siguientes. El configurador ajusta las reglas de los entornos dev y conserva los CIDR previos. Si cambió la IP, proporcionar --admin-cidr con la IP pública actual y /32. El token se introduce en el prompt oculto de gh. Si ya está en dev-dns, omitir el primer comando. GitHub no permite recuperar el valor del secreto desde academic. Usar un token con permiso DNS Edit solo sobre miguelinfra.com.

```bash
gh secret set CLOUDFLARE_API_TOKEN --env dev-dns
python3 deploy/scripts/configure_pipeline_github.py --zone-id "$(gh variable get CLOUDFLARE_ZONE_ID --env academic)"
```

3. Comprobar que dev-dns, dev-ecs, dev-infrastructure y dev-deploy exigen revisor, sin omitir reglas, y solo permiten main. Verificar DNS_AUTOMATION_READY=true y certificado emitido para *.miguelinfra.com. Configurar antes de crear el rol de ECS. Los permisos de CloudFormation incluyen administración de redes, balanceadores y ECS en us-east-1. Revisarlos en ci.yml.
4. Preparar permisos de EKS y base de ECS. Los comandos siguientes generan vistas previas. El plan de Terraform debe mostrar solo la actualización ACM de infra_support. Detenerse ante diferencias adicionales. El change set de ECS crea roles y ECR persistentes, sin VPC ni servicio. Revisarlo en CloudFormation. No compartir ni subir el plan.

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = 455982475279 &&
terraform -chdir=deploy/bootstrap init -lockfile=readonly &&
terraform -chdir=deploy/bootstrap plan -out=acm.tfplan &&
aws cloudformation deploy --region us-east-1 --stack-name abuelito-ecs-ci --template-file deploy/ecs/ci.yml --capabilities CAPABILITY_NAMED_IAM --no-execute-changeset
```

5. Tras revisar y autorizar ambos cambios aplicar solo el plan guardado con `terraform -chdir=deploy/bootstrap apply acm.tfplan`. Ejecutar el change set revisado de abuelito-ecs-ci desde CloudFormation y esperar CREATE_COMPLETE. Borrar el plan local al terminar. No usar cdk deploy --all ni aplicar el proyecto Terraform de otro entorno.

## Operación

En Actions seleccionar EKS o ECS y empezar con plan. En EKS se revisa el plan de Terraform del mismo run antes de aprobar dev-infrastructure. En ECS plan compara recursos con digests de ejemplo. Crear publica las imágenes ARM64 de runner y migrator por digest y genera un change set exacto. Abrir prepare, revisar los cambios y aprobar execute solo si corresponden. Se bloquean borrados y reemplazos en crear. Si se rechaza la ejecución, revisar el change set pendiente y las imágenes publicadas. Para destruir, revisar el inventario antes de aprobar la retirada de DNS. El DNS se quita antes del borrado, por lo que si este se detiene hay que comprobarlo antes de reanudar el servicio.

ECS usa ALB HTTPS, Fargate en subred pública sin entrada directa desde Internet al contenedor y PostgreSQL 16 cifrado en subredes aisladas. La tarea de migración termina antes de iniciar la web. Se comprueban health y versión del commit vía TLS antes de publicar DNS. EKS conserva CodeBuild privado y su flujo de migración existente. Ambos usan bases independientes y nuevas al recrearse. Se guarda snapshot final al destruir y no se restaura automáticamente. No habilitan cobros reales ni comparten los secretos de pago de academic. Verificar costos residuales de ECR, snapshots y estado S3.

Registrar para cada ejecución commit, ambos digests, hashes de prisma/migrations/*/migration.sql, destino RDS, run y resultado de prueba manual. No registrar credenciales ni datos personales. La validación local no equivale a un despliegue real.
