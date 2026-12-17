"""Síntesis local, sin consultas a AWS ni assets en el assembly."""
import json
import os
import re
from pathlib import Path
import aws_cdk as cdk
from aws_cdk import (aws_iam as iam, aws_ec2 as ec2, aws_ecs as ecs, aws_ecs_patterns as patterns,
                     aws_rds as rds, aws_certificatemanager as acm, aws_logs as logs,
                     aws_secretsmanager as sm, aws_elasticloadbalancingv2 as elb)

ACCOUNT = "455982475279"
REGION = "us-east-1"
STACK = "Abuelito-ecs-dev"
CERT = f"arn:aws:acm:{REGION}:{ACCOUNT}:certificate/552e84af-4d44-4367-8424-3eb8c9934557"


def build():
    app = cdk.App(analytics_reporting=False)
    stack = cdk.Stack(app, STACK, env=cdk.Environment(account=ACCOUNT, region=REGION),
                      synthesizer=cdk.BootstraplessSynthesizer())
    vpc = ec2.Vpc(stack, "Network", nat_gateways=0, availability_zones=["us-east-1a", "us-east-1b"],
                  subnet_configuration=[
                      ec2.SubnetConfiguration(name="public", subnet_type=ec2.SubnetType.PUBLIC),
                      ec2.SubnetConfiguration(name="db", subnet_type=ec2.SubnetType.PRIVATE_ISOLATED)])
    cluster = ecs.Cluster(stack, "Cluster", vpc=vpc)
    passwords = {k: sm.Secret(stack, k, secret_name="abuelito/ecs-dev/" + k, generate_secret_string=sm.SecretStringGenerator(
        password_length=40, exclude_punctuation=True, include_space=False))
        for k in ("ADMIN_PASSWORD", "WEB_PASSWORD", "MIG_PASSWORD")}
    db = rds.DatabaseInstance(stack, "Database", vpc=vpc, publicly_accessible=False,
        engine=rds.DatabaseInstanceEngine.postgres(version=rds.PostgresEngineVersion.of("16", "16")),
        instance_type=ec2.InstanceType("t4g.micro"), database_name="abuelito",
        credentials=rds.Credentials.from_password("bootstrap", passwords["ADMIN_PASSWORD"].secret_value),
        storage_encrypted=True, allocated_storage=20, backup_retention=cdk.Duration.days(1),
        vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_ISOLATED),
        removal_policy=cdk.RemovalPolicy.SNAPSHOT)
    def role(name):
        return iam.Role.from_role_arn(stack, name,
            f"arn:aws:iam::{ACCOUNT}:role/abuelito-ecs-dev-{name}", mutable=False)
    task = ecs.FargateTaskDefinition(stack, "Task", task_role=role("app"), execution_role=role("pull"), cpu=512, memory_limit_mib=1024,
        runtime_platform=ecs.RuntimePlatform(cpu_architecture=ecs.CpuArchitecture.ARM64,
                                            operating_system_family=ecs.OperatingSystemFamily.LINUX))
    group = logs.LogGroup(stack, "Logs", retention=logs.RetentionDays.ONE_WEEK,
                          removal_policy=cdk.RemovalPolicy.DESTROY)
    def container(name, script, keys, essential):
        digest = os.environ[name + "_DIGEST"]
        if not re.fullmatch("sha256:[0-9a-f]{64}", digest):
            raise ValueError(name)
        uri = f"{ACCOUNT}.dkr.ecr.{REGION}.amazonaws.com/abuelito-ecs-dev@{digest}"
        return task.add_container(name, image=ecs.ContainerImage.from_registry(uri),
            logging=ecs.LogDrivers.aws_logs(stream_prefix=name, log_group=group),
            essential=essential, entry_point=["/bin/sh", "-ec"], command=[script],
            environment={"DB_HOST": db.db_instance_endpoint_address},
            secrets={k: ecs.Secret.from_secrets_manager(passwords[k]) for k in keys})
    init = container("MIG", Path(__file__).with_name("init.sh").read_text(), passwords, False)
    web = container("WEB", 'export DATABASE_URL="postgresql://webapp:$WEB_PASSWORD@$DB_HOST:5432/abuelito?sslmode=require"; unset WEB_PASSWORD; exec node server.js',
                    ["WEB_PASSWORD"], True)
    web.add_port_mappings(ecs.PortMapping(container_port=3000))
    web.add_container_dependencies(ecs.ContainerDependency(container=init, condition=ecs.ContainerDependencyCondition.SUCCESS))
    service = patterns.ApplicationLoadBalancedFargateService(stack, "App", cluster=cluster,
        task_definition=task, desired_count=1, assign_public_ip=True,
        task_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PUBLIC),
        circuit_breaker=ecs.DeploymentCircuitBreaker(rollback=True),
        load_balancer_name="abuelito-ecs-dev", protocol=elb.ApplicationProtocol.HTTPS,
        certificate=acm.Certificate.from_certificate_arn(stack, "Certificate", CERT),
        redirect_http=True, health_check_grace_period=cdk.Duration.seconds(120))
    service.target_group.configure_health_check(path="/api/health", healthy_http_codes="200")
    db.connections.allow_default_port_from(service.service)
    cdk.CfnOutput(stack, "AlbDns", value=service.load_balancer.load_balancer_dns_name)
    cdk.CfnOutput(stack, "DatabaseTarget", value=db.instance_identifier)
    return app.synth().get_stack_by_name(STACK).template


if __name__ == "__main__":
    print(json.dumps(build(), separators=(",", ":")))
