# Documentation Update Guidance for Kubernetes-Based System

This document outlines the necessary updates and new documentation required for the transition to a Kubernetes-based system, with a special focus on operating self-hosted stateful services (PostgreSQL, Redis, MinIO).

**Core Principle:** All documentation should be version-controlled (e.g., in Git alongside the codebase or in a dedicated documentation repository) and regularly reviewed and updated to reflect the current state of the system.

---

## 1. Updated Infrastructure Diagram

A visual representation of the new architecture is crucial for understanding the system.

*   **Content:**
    *   **Kubernetes Cluster:** Depict the control plane and worker nodes.
    *   **Namespaces:** Clearly show the logical separation for:
        *   Applications (`app-ns`)
        *   Datastore (`datastore-ns` for PostgreSQL)
        *   Message Brokers (`message-brokers-ns` for Redis)
        *   Object Storage (`object-storage-ns` for MinIO)
    *   **Key Application Deployments:** Illustrate the main application components within `app-ns`:
        *   API (Deployment)
        *   Celery Workers (Deployment)
        *   Celery Beat (StatefulSet)
        *   Flower (Deployment)
        *   WebApp (Deployment)
        *   Database Migrator (Job - transient)
        *   Other workers (CronJob - e.g., `sync-contentful-cronjob`, and on-demand Jobs like `execute-scheduled-task-job`)
    *   **Self-Hosted Stateful Services:** Show PostgreSQL, Redis, and MinIO within their respective namespaces, indicating their persistent storage (PVCs).
    *   **Ingress Controller:** Depict the Ingress controller (e.g., NGINX, Traefik, ALB Ingress) and how it routes external traffic to services in `app-ns`.
    *   **External Load Balancer:** Show the cloud provider's load balancer directing traffic to the Ingress controller.
    *   **Interaction with External Services:** If any external services remain (e.g., Contentful for content sourcing, Sentry for error tracking, external email provider), illustrate these connections.
    *   **CI/CD Pipeline Interaction:** Show the CI/CD pipeline's interaction with:
        *   Container Registry (pushing images)
        *   Kubernetes API Server (deploying manifests)
    *   **Monitoring & Logging Stack:** Briefly show the monitoring namespace with Prometheus/Grafana and the logging namespace with Loki/FluentBit (or EFK).
*   **Format:** Use a standard diagramming tool (e.g., diagrams.net/draw.io, Lucidchart, Miro). Ensure the diagram is clear, legible, and version-controlled.
*   **Comparison (Optional but Recommended):** If a diagram of the old AWS-specific architecture exists, a side-by-side comparison or a "before-and-after" section can be very helpful for team members transitioning.

---

## 2. Deployment Procedures (Runbooks)

Detailed, step-by-step procedures for deploying and managing applications and stateful services.

### Application Deployment

*   **Overview:** Reference the `cicd-pipeline-guidance.md` document for automated deployment strategies. This section should cover manual steps or checks if the pipeline isn't fully automated or for specific scenarios.
*   **Deploying New Application Versions:**
    *   How to trigger the CI/CD pipeline for a new release.
    *   Manual steps (if any) for updating image tags in Kubernetes manifests (e.g., if using Kustomize locally before a Git push, or directly modifying Helm values).
    *   Applying manifests using `kubectl apply -k` (for Kustomize), `helm upgrade --install`, or GitOps commit/sync procedures.
*   **Database Migration Execution:**
    *   How to trigger the `db-migration-job` (e.g., `kubectl apply -f migrations-k8s-manifest.yaml` or `kubectl create job --from=cronjob/...` if applicable).
    *   How to monitor the migration job's status and check logs.
    *   What to do if a migration job fails.
*   **Rollback Procedures:**
    *   Using `kubectl rollout undo deployment/<deployment-name>` for stateless applications.
    *   Considerations for rollbacks involving database schema changes (often requires a "rollback migration" or restoring the DB from backup).
    *   Reverting to a previous Git commit if using GitOps.

### Stateful Service Deployment/Management (NEW & CRITICAL)

*   **Initial Deployment:**
    *   Detailed steps for deploying PostgreSQL, Redis, and MinIO for the first time, referencing the examples in `stateful-services-deployment-examples.md`.
    *   Include namespace creation, Helm chart installation (with specific value file configurations), or Operator and Custom Resource application.
    *   Verification steps to ensure services are running correctly.
*   **Configuration Updates:**
    *   How to modify configurations (e.g., resource requests/limits, service-specific parameters).
    *   **Caution:** Emphasize that changes to stateful services should be done with extreme care, tested in a staging environment, and potentially during a maintenance window.
    *   Procedure: Update Helm values files or Operator CRs, then run `helm upgrade` or `kubectl apply`.
*   **Scaling Procedures:**
    *   **PostgreSQL/Redis:** Typically scaled by adjusting replica counts (if using HA setups via Operators) or instance sizes (vertical scaling - involves downtime or careful primary-replica switch). Consult Operator/chart documentation.
    *   **MinIO:** Scaling by adding more servers to a pool (if using MinIO Operator in distributed mode) or increasing PVC sizes (if possible and supported by the StorageClass).
*   **Version Upgrade Procedures (Major/Minor):**
    *   **CRITICAL:** These are high-risk operations.
    *   Always refer to the official documentation of the chosen Helm chart or Kubernetes Operator for the specific stateful service.
    *   General steps:
        1.  **Backup Data:** Ensure a complete, verified backup exists before starting.
        2.  **Review Release Notes:** Understand breaking changes and upgrade requirements.
        3.  **Test in Staging:** Perform the upgrade in a non-production environment first.
        4.  **Follow Operator/Chart Guide:** This might involve updating the Operator, then updating the CRD, or changing image tags in Helm values.
        5.  **Monitor Closely:** Observe logs and metrics during and after the upgrade.

### Secrets Management

*   Procedures for creating, updating, and deleting secrets, depending on the chosen method (refer to `cicd-pipeline-guidance.md`):
    *   **Direct `kubectl apply`:** Steps for encrypting, storing, decrypting, and applying secret manifests.
    *   **Sealed Secrets:** Workflow for using `kubeseal` CLI, committing `SealedSecret` CRs, and verifying decryption by the controller.
    *   **HashiCorp Vault:** How to add/update secrets in Vault, configure access policies, and ensure applications are correctly picking them up.
    *   **CI/CD Variables:** How to update secrets in the CI/CD platform and ensure they are securely passed to the deployment process.

---

## 3. Operational Runbooks (NEW & CRITICAL for Self-Hosted Services)

Guides for day-to-day operations, troubleshooting, and disaster recovery.

### Monitoring & Alerting

*   **Dashboard Access:** Link to the Grafana instance and specific dashboards for:
    *   Kubernetes cluster overview.
    *   Application performance (API, WebApp, Celery).
    *   PostgreSQL, Redis, MinIO.
*   **Key Alerts:** For each stateful service, list critical alerts (from `monitoring-logging-guidance.md`) and provide initial troubleshooting steps or escalation paths for each.
*   **Health Checks:**
    *   `kubectl` commands to check pod status, logs, and events for stateful services.
    *   CLI commands for each service (e.g., `psql` to connect to PostgreSQL, `redis-cli ping`, `mc admin info myminio` for MinIO) to verify operational status.

### Backup Procedures

*   **PostgreSQL:**
    *   Automated: How to verify automated backups are running (e.g., checking logs of backup jobs, status of `ScheduledBackup` CRs if using an Operator).
    *   Manual: Step-by-step for triggering a manual backup (e.g., `pg_dump` command, or Operator-specific CLI/CR for on-demand backup).
    *   Location of backup artifacts (e.g., S3 bucket, NFS mount).
*   **Redis (if persistence is enabled and backups configured):**
    *   Automated: How to check RDB snapshot or AOF rewrite status.
    *   Manual: How to trigger an RDB save (`redis-cli SAVE` or `BGSAVE`).
    *   Location of RDB files/AOF logs.
*   **MinIO:**
    *   Automated: How to verify `mc mirror` jobs or other replication mechanisms.
    *   Manual: Steps for using `mc mirror` to back up buckets to another location.
    *   Location of backup artifacts.

### Restore Procedures

*   **PostgreSQL:**
    *   Step-by-step for restoring from a backup (e.g., `pg_restore`, or Operator-specific restore procedures).
    *   Scenarios: Full database restore, Point-in-Time Recovery (PITR) if configured.
    *   Expected RTO/RPO.
*   **Redis (if applicable):**
    *   Steps to restore from an RDB file or AOF log.
*   **MinIO:**
    *   Steps to restore buckets/objects from backup using `mc cp` or `mc mirror`.
*   **General:** Emphasize testing restore procedures regularly in a non-production environment.

### Troubleshooting Common Issues

*   **Connectivity:**
    *   Debugging DNS resolution issues within the cluster (`nslookup <service-name>.<namespace>`).
    *   Checking NetworkPolicies (`kubectl get networkpolicy -n <namespace>`).
    *   Using `netcat` or `telnet` from application pods to stateful service ports.
*   **Persistent Volume Claims (PVCs):**
    *   Checking PVC status (`kubectl get pvc -n <namespace>`).
    *   Troubleshooting "Pending" PVCs (StorageClass issues, resource quotas).
    *   Handling full disks (resizing PVCs if supported by StorageClass, data archival/deletion).
*   **Performance Degradation:**
    *   Initial checks: Review Grafana dashboards for resource saturation (CPU, memory, IO) on stateful service pods and nodes.
    *   Check application logs for errors or increased latency.
    *   **PostgreSQL:** Check for slow queries, connection pool exhaustion, index issues.
    *   **Redis:** Check for high memory usage, eviction storms, slow commands.
    *   **MinIO:** Check for network bottlenecks, disk IO performance.
*   **Operator/Helm Specifics:**
    *   How to check logs of the Operator pods themselves.
    *   Common `kubectl describe <crd-instance>` commands to get status and events.
    *   Links to Operator/Helm chart troubleshooting guides.

### Disaster Recovery (DR) Outline

*   **Scope:** High-level strategy for recovering the entire application stack in a new Kubernetes cluster or region if the primary becomes unavailable.
*   **Key Steps:**
    1.  Provision a new Kubernetes cluster.
    2.  Deploy monitoring, logging, and other essential cluster services.
    3.  Restore stateful services from off-site backups (this is the most critical and time-consuming part).
        *   PostgreSQL from off-site backup.
        *   Redis (if state is critical and backed up off-site).
        *   MinIO from off-site backup.
    4.  Deploy application manifests (pointing to restored stateful services).
    5.  Update DNS records to point to the new environment.
    6.  Perform thorough testing.
*   **Considerations:** Data replication strategies (synchronous/asynchronous to a DR site), RTO/RPO for DR, infrastructure provisioning automation.

---

## 4. Access Control and Security

*   **Kubernetes RBAC:**
    *   Overview of how Role-Based Access Control is used to manage permissions to the Kubernetes API.
    *   Links to documentation on defined `Roles` and `RoleBindings` (or `ClusterRoles` / `ClusterRoleBindings`).
    *   Procedure for requesting new permissions or changes.
*   **NetworkPolicies:**
    *   Brief explanation of what NetworkPolicies are and why they are used (refer to `network-policies-examples.yaml`).
    *   How to view existing policies.
    *   Process for requesting changes or new policies.
*   **Security for Self-Hosted Services:**
    *   **PostgreSQL:** Database user management, roles, and permissions. Best practices for securing `pg_hba.conf` equivalent in K8s (often managed by Operator).
    *   **Redis:** Use of passwords (`requirepass`), Redis ACLs (if using Redis 6+).
    *   **MinIO:** Bucket policies, user policies, access key management. Importance of rotating credentials.
    *   Network exposure: Emphasize that stateful services should generally not be exposed directly to the internet; access should be via applications within the cluster.

---

## 5. Contact Information / Escalation Paths

*   Clear table or list defining:
    *   **Area of Concern:** (e.g., Kubernetes Cluster, API Application, PostgreSQL, CI/CD Pipeline).
    *   **Primary Contact/Team:** (e.g., SRE Team, Backend Dev Team, Data Team).
    *   **Escalation Point:** (e.g., Lead SRE, Dev Lead).
    *   **Communication Channels:** (e.g., Slack channels, ticketing system).

This structured approach to documentation will help ensure that the knowledge required to operate and maintain the Kubernetes-based system is accessible, accurate, and up-to-date.I have successfully created the `documentation-update-guidance.md` file.

The document provides comprehensive guidance on updating and creating documentation for the Kubernetes-based system, with a strong focus on self-hosted stateful services. It covers:

1.  **Updated Infrastructure Diagram:**
    *   Details what the new Kubernetes architecture diagram should illustrate, including namespaces, application deployments, self-hosted stateful services, Ingress, CI/CD interaction, and monitoring/logging stacks.
    *   Suggests contrasting with the old AWS-specific diagram.

2.  **Deployment Procedures (Runbooks):**
    *   **Application Deployment:** Steps for deploying applications (referencing CI/CD), updating image tags, applying manifests, database migration, and rollback procedures.
    *   **Stateful Service Deployment/Management:** Covers initial deployment (referencing `stateful-services-deployment-examples.md`), configuration updates, scaling, and critical version upgrade procedures.
    *   **Secrets Management:** Procedures for updating/adding secrets based on chosen methods.

3.  **Operational Runbooks (NEW & CRITICAL for Self-Hosted Services):**
    *   **Monitoring & Alerting:** Accessing Grafana dashboards, key alerts, and health check methods for PostgreSQL, Redis, and MinIO.
    *   **Backup Procedures:** Verifying automated backups, triggering manual backups, and locating backup artifacts for each stateful service.
    *   **Restore Procedures:** Step-by-step guides for restoring each stateful service, considering different scenarios and RTO/RPO.
    *   **Troubleshooting Common Issues:** Covers connectivity, PVCs, performance degradation, and Operator/Helm specific tips.
    *   **Disaster Recovery (DR) Outline:** High-level strategy for recovering the application stack.

4.  **Access Control and Security:**
    *   Overview of Kubernetes RBAC, NetworkPolicies, and security considerations for self-hosted PostgreSQL, Redis, and MinIO.

5.  **Contact Information / Escalation Paths:**
    *   Guidance on defining who to contact for different issues.

The document also emphasizes version control and regular review of all documentation. The content fulfills all the requirements of the subtask.
