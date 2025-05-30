# CI/CD Pipeline Guidance for Kubernetes Deployments

This document provides guidance on adapting existing CI/CD pipelines (e.g., GitHub Actions) for deploying applications and self-hosted stateful services to Kubernetes.

## 1. Overview of CI/CD Goals for Kubernetes

Transitioning to Kubernetes, our CI/CD pipelines aim to achieve:

*   **Automated Builds, Image Pushes, and Deployments:** Seamlessly build Docker images for all application components (backend, webapp, workers), push them to a container registry, and deploy them to the Kubernetes cluster.
*   **Environment Promotion:** Establish a clear and reliable process for promoting builds and configurations through various environments (e.g., development -> staging -> production).
*   **Infrastructure as Code (IaC) for Application and Stateful Services:** Manage the deployment and configuration of both stateless applications and stateful services (PostgreSQL, Redis, MinIO) using version-controlled manifests and automated processes.

## 2. Key Pipeline Stages

The CI/CD pipeline will generally consist of the following key stages:

### Build Stage

This stage is responsible for creating containerized versions of our applications.

*   **Checkout Code:**
    ```yaml
    # Example: GitHub Actions step
    - name: Checkout code
      uses: actions/checkout@v3
    ```
*   **Build Docker Images:**
    *   Backend: `docker build -t YOUR_REGISTRY/backend:TAG -f packages/backend/Dockerfile .`
    *   WebApp: `docker build -t YOUR_REGISTRY/webapp:TAG -f packages/webapp/Dockerfile .`
    *   Workers: `docker build -t YOUR_REGISTRY/workers:TAG -f packages/workers/Dockerfile.k8s .`
    *(Replace `YOUR_REGISTRY` with your container registry, e.g., ECR, Docker Hub, GCR)*
*   **Tag Images Appropriately:**
    *   Use Git commit SHA for development/feature branches (e.g., `your-registry/app:git-sha-abcdef`).
    *   Use semantic version numbers for releases/tags (e.g., `your-registry/app:v1.2.3`).
*   **Push Images to Container Registry:**
    ```bash
    docker push YOUR_REGISTRY/backend:TAG
    docker push YOUR_REGISTRY/webapp:TAG
    docker push YOUR_REGISTRY/workers:TAG
    ```

### Deploy Stateful Infrastructure Stage (New & Critical)

This stage manages the lifecycle of our self-hosted stateful services. It might be a separate, less frequently run pipeline or an early, carefully managed stage in the main application pipeline, especially for initial setup or major version upgrades.

*   **Approach:** Use Helm for deploying packaged charts or `kubectl apply` for operator-managed Custom Resources (CRs).
*   **Idempotency:** Ensure deployment scripts are idempotent (can be run multiple times with the same outcome). Helm `upgrade --install` is generally idempotent.
*   **Example: Deploy/Upgrade PostgreSQL (using Helm):**
    ```bash
    # Ensure Helm is configured for the target K8s cluster
    helm upgrade --install my-postgres bitnami/postgresql \
      --namespace datastore \
      --create-namespace \
      --values values-postgres-${ENVIRONMENT}.yaml \ # Environment-specific values
      --set auth.password="SECRET_POSTGRES_PASSWORD" # Inject secret
      # Ensure service name aligns with app config (e.g., postgresql-primary.datastore.svc.cluster.local)
    ```
*   **Example: Deploy/Upgrade Redis (using Operator CR):**
    ```bash
    # Update the Redis Custom Resource file (e.g., redis-cr.yaml) with desired version or config
    # sed -i "s/imageTag: .*/imageTag: new-version/g" redis-cr.yaml
    kubectl apply -f redis-cr.yaml -n message-brokers
    ```
*   **Example: Deploy/Upgrade MinIO (using Helm):**
    ```bash
    helm upgrade --install my-minio minio/minio \
      --namespace object-storage \
      --create-namespace \
      --values values-minio-${ENVIRONMENT}.yaml \
      --set accessKey="SECRET_MINIO_ACCESS_KEY" \
      --set secretKey="SECRET_MINIO_SECRET_KEY"
      # Ensure service name aligns (e.g., minio.object-storage.svc.cluster.local)
    ```
*   **Caution:** Updates to stateful services (especially schema changes or version upgrades) require careful planning, potential maintenance windows, and thorough testing of backup/restore procedures.

### Deploy Application Stage

This stage deploys the stateless application components.

*   **Update Kubernetes Manifests with Image Tags:**
    *   **Using Kustomize:**
        ```bash
        cd kustomize/overlays/${ENVIRONMENT}
        kustomize edit set image YOUR_REGISTRY/backend=YOUR_REGISTRY/backend:NEW_TAG
        kustomize edit set image YOUR_REGISTRY/webapp=YOUR_REGISTRY/webapp:NEW_TAG
        kustomize edit set image YOUR_REGISTRY/workers=YOUR_REGISTRY/workers:NEW_TAG
        # The output of 'kustomize build' will have updated image tags
        ```
    *   **Using Helm:** Update `image.tag` values in your `values-${ENVIRONMENT}.yaml` file or pass via `--set` flags.
        ```bash
        helm upgrade --install my-app ./charts/my-app \
          --namespace app-ns \
          --values values-app-${ENVIRONMENT}.yaml \
          --set backend.image.tag=NEW_BACKEND_TAG \
          --set webapp.image.tag=NEW_WEBAPP_TAG \
          --set workers.image.tag=NEW_WORKER_TAG
        ```
*   **Apply Application Manifests:**
    *   **Using `kubectl apply` (often with Kustomize):**
        ```bash
        kustomize build kustomize/overlays/${ENVIRONMENT} | kubectl apply -f -
        # Or apply individual manifest files if not using Kustomize/Helm
        # kubectl apply -f api-k8s-manifests.yaml -n app-ns
        # kubectl apply -f celery-k8s-manifests.yaml -n app-ns
        # ... etc.
        ```
    *   **Using Helm:** (Covered in the image tag update example above)
*   **Run Database Migrations:**
    *   This typically involves running a Kubernetes Job.
    *   **Option 1: Create Job from a CronJob template (if `db-migration-job` is primarily a CronJob):**
        ```bash
        # Ensure the CronJob 'sync-contentful-cronjob' exists as a template
        # This command creates a one-off Job from the CronJob's Job template.
        # Note: The 'db-migration-job' from previous tasks was a simple Job, not a CronJob.
        # If 'migrations-k8s-manifest.yaml' defines a Job (not CronJob), apply it directly.
        # For a generic migration job from a CronJob template:
        # kubectl create job --from=cronjob/your-cronjob-template-for-migrations db-migration-run-${TIMESTAMP} -n app-ns
        ```
    *   **Option 2: Apply a dedicated Job manifest (if `migrations-k8s-manifest.yaml` is a Job):**
        ```bash
        # If migrations-k8s-manifest.yaml is parameterized or image needs updating:
        # Update image tag in migrations-k8s-manifest.yaml if necessary (e.g., using sed or yq)
        # sed -i "s|image: YOUR_ECR_REPO_URI/backend:YOUR_TAG|image: YOUR_ECR_REPO_URI/backend:NEW_TAG|g" migrations-k8s-manifest.yaml
        kubectl apply -f migrations-k8s-manifest.yaml -n app-ns
        # Wait for job completion (custom script may be needed to monitor job status)
        ```

### Secrets Management Integration

Managing secrets securely is paramount.

*   **Direct `kubectl apply` of Secret Manifests:**
    *   Requires encrypting secret files at rest (e.g., using `ansible-vault`, `git-crypt`, or CI/CD platform's secret handling for the files themselves).
    *   The decrypted secret YAML is applied during the pipeline.
    *   *Conceptual Step:*
        ```bash
        # Decrypt secret file (e.g., api-secrets.yaml.gpg)
        gpg --decrypt api-secrets.yaml.gpg > api-secrets.yaml
        kubectl apply -f api-secrets.yaml
        rm api-secrets.yaml # Clean up decrypted file
        ```
*   **Sealed Secrets (GitOps-friendly):**
    *   Install Sealed Secrets controller in the cluster.
    *   Encrypt secrets locally using `kubeseal` CLI, committing the `SealedSecret` CRD to Git.
    *   The controller decrypts it and creates a regular `Secret`.
    *   *Conceptual Step (local/dev):*
        ```bash
        # Create a regular Secret YAML
        kubectl create secret generic mysecret --from-literal=password='supersecret' --dry-run=client -o yaml > mysecret.yaml
        # Seal it
        kubeseal < mysecret.yaml > mysealedsecret.yaml
        # Commit mysealedsecret.yaml to Git
        ```
    *   *CI/CD Step:*
        ```bash
        # Apply the SealedSecret manifest (already in Git)
        kubectl apply -f path/to/mysealedsecret.yaml
        ```
*   **HashiCorp Vault Integration:**
    *   Use Vault Agent Injector or Vault CSI Provider to dynamically inject secrets into Pods.
    *   CI/CD pipeline configures roles and policies in Vault and annotates Deployments for injection.
    *   No direct handling of Kubernetes `Secret` objects by CI/CD for application secrets.
*   **Injecting Secrets via CI/CD Environment Variables (Less Secure for some configurations):**
    *   Store secrets in the CI/CD system's secure environment variables.
    *   During deployment, substitute these into Kubernetes manifest templates or pass them to `kubectl create secret` commands.
    *   Risk: Secrets might be exposed in CI logs if not handled carefully.

### Testing Stage (Post-Deployment)

Verify the deployment's health and functionality.

*   **Smoke Tests:** Simple checks to ensure services are up and responding (e.g., hitting a health check endpoint).
    ```bash
    # Example:
    kubectl port-forward service/api-service 8080:80 -n app-ns &
    sleep 5
    curl http://localhost:8080/health || exit 1 # Fail pipeline if health check fails
    kill %1
    ```
*   **Integration Tests:** More comprehensive tests that check interactions between services. This might involve running a test suite against the newly deployed environment.

### Environment Promotion

Promote tested and verified builds/configurations to subsequent environments.

*   **Strategies:**
    *   **Git Branching/Tagging:** Promote by merging changes from a `develop` branch to a `staging` branch, then to `main` (production). Pipelines trigger based on pushes to these branches.
    *   **Kustomize Overlays:** Each environment has its own Kustomize overlay. Promotion involves updating the base image versions or configurations in the target environment's overlay.
        ```bash
        # Promote backend image to staging
        cd kustomize/overlays/staging
        kustomize edit set image YOUR_REGISTRY/backend=YOUR_REGISTRY/backend:TAG_FROM_DEV_BUILD
        git commit -am "Promote backend to staging with image TAG_FROM_DEV_BUILD" && git push
        ```
    *   **Helm Value Files:** Use separate `values-${ENVIRONMENT}.yaml` files. Promotion involves updating image tags or other parameters in the target environment's values file.
    *   **GitOps (Argo CD, Flux):** Promotion is often managed by updating image tags or configuration in Git repositories that these tools monitor.

## 3. Example Tools for CI/CD with Kubernetes

*   **GitHub Actions:** (Existing) Workflow automation.
*   **`kubectl`:** Command-line tool for interacting with the Kubernetes API. Essential for applying manifests, managing resources.
*   **Helm:** Package manager for Kubernetes. Useful for deploying third-party applications (like databases) and managing complex application releases.
*   **Kustomize:** Tool for customizing Kubernetes configurations without templating. Good for managing environment-specific overlays.
*   **Argo CD / Flux:** GitOps tools that continuously monitor Git repositories and automatically sync desired state to the Kubernetes cluster. Highly recommended for robust, declarative deployments.

## 4. Important Considerations

*   **Rollbacks:**
    *   **Application Deployments:** Kubernetes `Deployment` objects support rollbacks to previous revisions (`kubectl rollout undo deployment/my-app`).
    *   **Stateful Services:** Rollbacks are complex and risky. Prioritize restoring from backups. For configuration changes, version control your Helm values/CRs to revert to a previous known good state. Database schema rollbacks often require specific migration scripts.
    *   **Database Migrations:** Implement backward-compatible migration steps or have a clear rollback plan for each migration.
*   **Permissions:**
    *   The CI/CD system (e.g., GitHub Actions runner) needs appropriate permissions (e.g., Kubernetes RBAC roles, container registry credentials) to interact with the cluster and registry.
    *   Follow the principle of least privilege.
*   **Environment-Specific Configurations:**
    *   Use ConfigMaps for non-sensitive configuration data.
    *   Use Secrets for sensitive data.
    *   Employ Kustomize overlays or Helm value files to manage differences in configurations (resource limits, domain names, feature flags) across environments.

This guidance provides a starting point. The specifics of your CI/CD pipeline will evolve based on your chosen tools, team practices, and application complexity.I have successfully created the `cicd-pipeline-guidance.md` file.

The document covers the following sections as requested:

1.  **Overview of CI/CD Goals for Kubernetes:**
    *   Automated builds, image pushes, and deployments.
    *   Environment promotion.
    *   Infrastructure as Code for application and stateful service deployments.

2.  **Key Pipeline Stages:**
    *   **Build Stage:** Checkout, Docker image building for backend, webapp, and workers, image tagging, and pushing to a container registry.
    *   **Deploy Stateful Infrastructure Stage:** Explanation of its importance, methods (Helm, Operator CRs), idempotency, and conceptual examples for PostgreSQL, Redis, and MinIO.
    *   **Deploy Application Stage:** Updating manifests with image tags (using Kustomize or Helm examples), applying manifests, and running database migrations (with options for Job or CronJob-based approaches).
    *   **Secrets Management Integration:** Strategies including direct `kubectl apply`, Sealed Secrets, HashiCorp Vault, and CI/CD environment variable injection, with conceptual examples.
    *   **Testing Stage (Post-Deployment):** Smoke tests and integration tests, with a conceptual smoke test example.
    *   **Environment Promotion:** Strategies like Git branching, Kustomize overlays, Helm value files, and GitOps.

3.  **Example Tools for CI/CD with Kubernetes:**
    *   Lists GitHub Actions, `kubectl`, Helm, Kustomize, Argo CD, and Flux.

4.  **Important Considerations:**
    *   **Rollbacks:** Strategies for applications and stateful services, and database migrations.
    *   **Permissions:** CI/CD system permissions to Kubernetes and container registry.
    *   **Environment-Specific Configurations:** Using ConfigMaps, Secrets, Kustomize, or Helm values.

Brief pseudocode and conceptual examples are provided for pipeline steps, particularly for stateful service deployment and secrets management.
The content aims to provide comprehensive guidance for adapting CI/CD pipelines to a Kubernetes environment.
