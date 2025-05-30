# Testing and Validation Guidance for Kubernetes Deployments

This document provides guidance on testing and validating applications and self-hosted stateful services (PostgreSQL, Redis, MinIO) deployed to Kubernetes.

## 1. General Application Testing in Kubernetes

While many existing testing practices remain relevant, Kubernetes introduces new dimensions to consider.

*   **Unit Tests:**
    *   **Focus:** Test individual functions, classes, or modules in isolation.
    *   **Environment:** Continue as part of the development lifecycle, run locally or in early CI stages. No specific Kubernetes dependency.
    *   **Tools:** Standard language-specific testing frameworks (e.g., `pytest` for Python, `JUnit` for Java, `Jest`/`Mocha` for Node.js/React).

*   **Integration Tests:**
    *   **Focus:** Verify interactions between different components/services of your application within the Kubernetes cluster.
    *   **Environment:** Typically run in a dedicated test/staging Kubernetes environment.
    *   **Key Checks:**
        *   Services can communicate using internal Kubernetes DNS names (e.g., `api-service.app-ns.svc.cluster.local`).
        *   API endpoints function correctly when called by other services or test clients.
        *   Celery tasks are successfully created, picked up by workers, and processed (e.g., interacting with Redis for message broking and PostgreSQL for results/state).
        *   Webapp can fetch data from the backend API.
    *   **Tools:** Test frameworks like `pytest` (with HTTP clients like `requests`), Postman/Newman for API testing.

*   **End-to-End (E2E) Tests:**
    *   **Focus:** Simulate real user workflows from the user interface (if applicable) through the entire system.
    *   **Environment:** Staging or a production-like Kubernetes environment.
    *   **Key Checks:**
        *   User authentication and authorization flows.
        *   Core application features involving multiple services (e.g., user submits form on webapp -> API processes -> Celery worker performs background task -> database updated -> user sees result).
        *   Traffic routing through Ingress controllers to the correct services.
    *   **Tools:** UI automation frameworks like Selenium, Cypress, Playwright.

*   **Configuration Testing:**
    *   **Focus:** Verify that environment-specific configurations (from ConfigMaps, environment variables) are correctly loaded and applied by applications in each environment.
    *   **Key Checks:**
        *   Applications connect to the correct database, Redis instance, MinIO endpoint for the environment.
        *   Feature flags or behavior toggles are correctly set.
        *   Resource limits, logging levels, etc., are appropriate for the environment.
    *   **Method:** Inspect application logs for loaded configuration, use application health/info endpoints that expose current settings, or run tests that assert behavior based on configuration.

*   **Secrets Testing:**
    *   **Focus:** Ensure applications can securely access and use necessary secrets (API keys, database credentials, MinIO keys).
    *   **Key Checks:**
        *   Applications can successfully connect to services requiring authentication.
        *   Secrets are not exposed in logs or unencrypted ConfigMaps.
        *   If using an ExternalSecrets operator or Vault, ensure the injection mechanism works correctly.
    *   **Method:** Run application startup checks, attempt connections to secured services. **Do not log actual secret values.**

## 2. Testing Stateful Services (NEW & CRITICAL)

Testing self-hosted stateful services is crucial for data integrity, availability, and performance.

### Data Persistence Testing

*   **Applies to:** PostgreSQL, Redis (if persistence enabled), MinIO.
*   **Focus:** Verify that data written to these services survives pod restarts, node rescheduling, and planned maintenance activities.
*   **Test Steps:**
    1.  **Write Data:** Create sample data in the service (e.g., records in PostgreSQL, keys in Redis, objects in MinIO).
    2.  **Simulate Disruption:**
        *   Delete a pod for the stateful service and let Kubernetes reschedule it.
        *   Scale a Deployment/StatefulSet down to zero replicas and then back up.
        *   If possible and safe, simulate node draining (cordon and drain a node where a stateful service pod is running).
    3.  **Verify Data:** After the service pod(s) are back up and running, retrieve the data written in step 1 and verify its integrity and availability.
    4.  **CRUD Operations:** Perform create, read, update, and delete operations on the data to ensure full functionality.

### Backup and Restore Testing

*   **Applies to:** PostgreSQL, MinIO (Redis if AOF/RDB persistence is critical for recovery).
*   **Focus:** Validate the backup process and, more importantly, the ability to restore data successfully within acceptable timeframes.
*   **PostgreSQL:**
    *   **Procedure:** Regularly test `pg_dump`/`pg_restore` or the backup/restore mechanisms provided by your PostgreSQL Operator (e.g., Barman, pgBackRest, CloudNativePG's `Backup` and `ScheduledBackup` CRDs).
    *   **Scenario:** Simulate data loss (e.g., drop a table, corrupt data in a test database).
    *   **Validation:** Restore from backup and verify data consistency and integrity. Measure Recovery Time Objective (RTO - how long it takes to restore) and Recovery Point Objective (RPO - how much data loss is acceptable). Test Point-in-Time Recovery (PITR) if configured.
*   **MinIO:**
    *   **Procedure:** Test bucket replication (`mc mirror`) if used for backups. Test restoring data from backups (e.g., from a replicated location or filesystem backup) to a new or existing MinIO instance/bucket.
    *   **Scenario:** Delete objects or an entire bucket in a test environment.
    *   **Validation:** Restore the data and verify its completeness and accessibility.
*   **Redis (if persistence is critical):**
    *   **Procedure:** If using RDB snapshots or AOF logs for persistence, test restoring a Redis instance from these files.
    *   **Scenario:** Flush data from a test Redis instance.
    *   **Validation:** Restart Redis or load the backup file and verify that the data is restored.

### Failure Recovery / High Availability (HA) Testing

*   **Applies to:** Services deployed in a High Availability configuration.
*   **PostgreSQL (if using an Operator/Helm chart configured for HA):**
    *   **Scenario:** Simulate primary node/pod failure (e.g., delete the primary pod, cordon the node running the primary).
    *   **Validation:**
        *   Verify that automatic failover to a replica occurs.
        *   Measure the time taken for failover.
        *   Ensure applications can reconnect to the new primary.
        *   Verify data consistency after failover (e.g., check for data loss, though some minor loss might be acceptable depending on RPO and replication mode - synchronous vs. asynchronous).
*   **Redis (if using Sentinel/Cluster via Operator/Helm):**
    *   **Scenario:** Simulate Redis master node/pod failure.
    *   **Validation:** Verify automatic failover to a replica and that applications can continue to read/write data.
*   **MinIO (if deployed in distributed/erasure coding mode):**
    *   **Scenario:** Simulate node/disk failures (e.g., take down a MinIO server pod, simulate disk unavailability if possible in a test environment).
    *   **Validation:** Verify that data remains accessible and that the cluster remains operational (based on the erasure coding setup, e.g., can tolerate X node/disk failures). Test data integrity for objects accessed during the simulated failure.

### Performance and Load Testing

*   **Applies to:** All stateful services.
*   **Focus:** Understand how these services perform under expected and peak load conditions. Identify bottlenecks and determine necessary resource allocations.
*   **Procedure:**
    1.  Define realistic load scenarios based on expected application usage.
    2.  Use load testing tools to generate traffic.
    3.  Monitor key performance indicators (KPIs) for each service (see Monitoring Guidance for examples).
*   **Key Checks:**
    *   **PostgreSQL:** Query latency, transactions per second (TPS), index performance, CPU/memory/IOPS usage.
    *   **Redis:** Operations per second, latency, memory usage, cache hit/miss rates.
    *   **MinIO:** Throughput (MB/s or GB/s for reads/writes), request latency (GET, PUT), concurrent connections.
*   **Tools:**
    *   **k6:** Modern load testing tool for developers and testers.
    *   **Locust:** Open-source load testing tool, define user behavior with Python code.
    *   `pgbench` (for PostgreSQL), `redis-benchmark` (for Redis).
*   **Outcome:** Identify bottlenecks, tune service configurations (e.g., PostgreSQL indexing, Redis eviction policies, MinIO resource allocation), and right-size Kubernetes resource requests/limits.

## 3. Kubernetes-Specific Validation

Beyond application and stateful service functionality, validate the Kubernetes configuration itself.

*   **Scalability:**
    *   If Horizontal Pod Autoscalers (HPAs) are configured for stateless application components (e.g., API, Celery workers), test that they scale pods up and down based on defined metrics (CPU, memory, custom metrics).
    *   **Tools:** Generate load (using `k6`, `locust`) and observe HPA behavior (`kubectl get hpa`).
*   **NetworkPolicies:**
    *   **Focus:** Verify that NetworkPolicies correctly restrict traffic as intended (e.g., default deny, specific allow rules).
    *   **Method:**
        *   Attempt to connect from pods that *should not* have access to a protected service.
        *   Verify that pods that *should* have access can connect.
        *   Use tools like `netcat` or `curl` from within pods to test connectivity.
        *   Some tools like `np-viewer` or Cilium's Hubble (if using Cilium CNI) can help visualize policy effects.
*   **Resource Usage & Sizing:**
    *   **Focus:** Ensure resource requests and limits are appropriately set for all pods.
    *   **Method:** Monitor actual CPU and memory usage under load (using Prometheus/Grafana). Compare with defined requests/limits. Adjust as needed to prevent resource starvation or over-provisioning.
*   **Ingress/Service Routing:**
    *   **Focus:** Verify that external traffic is correctly routed via the Ingress controller to the appropriate services (API, WebApp, Flower).
    *   **Method:** Test all defined Ingress hostnames and paths. Ensure internal service-to-service communication uses correct ClusterIPs/DNS.
*   **Log Verification:**
    *   **Focus:** Confirm that application and system logs are being collected, aggregated, and are searchable in your chosen logging system (e.g., Loki/Grafana, EFK).
    *   **Method:** Generate test log messages from applications. Search for these messages in the logging dashboard. Verify log format and metadata.
*   **Metrics Verification:**
    *   **Focus:** Ensure metrics from the cluster, applications (including custom metrics), and stateful service exporters are visible and correctly reported in Prometheus/Grafana.
    *   **Method:** Check Grafana dashboards for expected metrics. Trigger conditions that should change metric values and verify the changes are reflected.

By implementing a comprehensive testing and validation strategy, you can increase confidence in the stability, reliability, and performance of your Kubernetes-based application platform.
