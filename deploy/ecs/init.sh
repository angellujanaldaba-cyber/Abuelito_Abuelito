set -eu
export DATABASE_URL="postgresql://bootstrap:$ADMIN_PASSWORD@$DB_HOST:5432/abuelito?sslmode=require"
node <<'JS'
const {PrismaClient} = require('@prisma/client')
const db = new PrismaClient()
async function prepare() {
  await db.$transaction(async tx => {
    await tx.$executeRawUnsafe("SELECT pg_advisory_xact_lock(310459)")
    for (const [user,password] of [['migrator',process.env.MIG_PASSWORD],['webapp',process.env.WEB_PASSWORD]]) {
      if (!/^[a-zA-Z0-9]{40}$/.test(password)) throw Error('Formato inválido')
      const rows = await tx.$queryRawUnsafe("SELECT rolname FROM pg_roles WHERE rolname=$1::name",user)
      if (!rows.length) await tx.$executeRawUnsafe("CREATE ROLE "+user+" LOGIN PASSWORD '"+password+"'")
    }
    await tx.$executeRawUnsafe('GRANT USAGE ON SCHEMA public TO webapp')
    await tx.$executeRawUnsafe('GRANT USAGE, CREATE ON SCHEMA public TO migrator')
    await tx.$executeRawUnsafe('GRANT migrator TO bootstrap')
    await tx.$executeRawUnsafe('ALTER DEFAULT PRIVILEGES FOR ROLE migrator IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO webapp')
    await tx.$executeRawUnsafe('ALTER DEFAULT PRIVILEGES FOR ROLE migrator IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO webapp')
    await tx.$executeRawUnsafe('REVOKE migrator FROM bootstrap')
  })
}
prepare().catch(()=>{console.error('Falló la preparación de roles'); process.exitCode=1}).finally(()=>db.$disconnect())
JS
unset ADMIN_PASSWORD WEB_PASSWORD
export DATABASE_URL="postgresql://migrator:$MIG_PASSWORD@$DB_HOST:5432/abuelito?sslmode=require"
./node_modules/.bin/prisma migrate deploy
echo 'REVOKE ALL ON TABLE public._prisma_migrations FROM webapp;' | ./node_modules/.bin/prisma db execute --stdin --schema prisma/schema.prisma
