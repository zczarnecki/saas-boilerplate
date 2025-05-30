# Monitoring and Logging Guidance for Kubernetes

This document provides guidance on setting up monitoring and logging for your Kubernetes cluster, applications, and self-hosted stateful services (PostgreSQL, Redis, MinIO).

## 1. Core Monitoring Stack (Prometheus & Grafana)

A robust monitoring stack is essential for understanding the health and performance of your Kubernetes cluster and the applications running on it.

*   **Prometheus:** An open-source systems monitoring and alerting toolkit. It collects and stores metrics as time series data, i.e., metrics information is stored with the timestamp at which it was recorded, alongside optional key-value pairs called labels.
*   **Grafana:** An open-source platform for monitoring and observability. It allows you to query, visualize, alert on, and explore metrics, logs, and traces wherever they are stored. It's commonly used with Prometheus to create dashboards.

**Recommendation:**
Deploy the `kube-prometheus-stack` Helm chart. This chart provides a comprehensive, pre-configured Kubernetes monitoring setup that includes:
*   Prometheus Operator (to manage Prometheus instances)
*   Prometheus (for metrics collection)
*   Grafana (for visualization and dashboards)
*   Alertmanager (for handling alerts)
*   Various exporters (e.g., `node_exporter` for node metrics, `kube-state-metrics` for cluster state)

**Helm Chart:**
```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install prometheus prometheus-community/kube-prometheus-stack --namespace monitoring --create-namespace
```
*(Consult the chart's documentation for configuration options.)*

**Key Metrics to Monitor:**

*   **Cluster Level:**
    *   **Node Status:** Node readiness, conditions (e.g., `MemoryPressure`, `DiskPressure`).
    *   **Resource Usage:** CPU, memory, and disk utilization per node and across the cluster.
    *   **Network I/O:** Network traffic (bytes in/out) for nodes and pods.
    *   **Pod Health:** Number of running, pending, failed pods; pod restart counts.
    *   **Kubernetes API Server:** Latency, error rates.
*   **Application Pods:**
    *   **Resource Usage:** CPU and memory usage per pod/container.
    *   **Restart Counts:** High restart counts can indicate issues.
    *   **Liveness & Readiness Probe Status:** Failures of these probes.
    *   **Application-Specific Metrics:** Any custom metrics exposed by your applications (e.g., request latency, error rates from your API).

## 2. Application Performance Monitoring (APM)

APM provides deeper insights into application behavior, helping to diagnose performance bottlenecks and errors. This includes distributed tracing, error tracking, and service maps.

*   **Existing X-Ray Setup:** The backend API currently uses AWS X-Ray, and the `aws-xray-daemon` sidecar is included in its Kubernetes deployment manifest. This can continue to function for the API.
*   **Considerations for Kubernetes:**
    *   If X-Ray proves difficult to integrate broadly across all services in Kubernetes or if a more unified APM solution is desired, consider alternatives.
    *   **Open Source Options:**
        *   **Jaeger:** An open-source, end-to-end distributed tracing system.
        *   **OpenTelemetry:** A collection of tools, APIs, and SDKs to instrument, generate, collect, and export telemetry data (metrics, logs, and traces). This is becoming an industry standard.
    *   **Commercial APM Tools:** Solutions like Datadog, Dynatrace, New Relic offer comprehensive APM suites but come with licensing costs.
*   **Recommendation:** Evaluate if the current X-Ray setup for the API is sufficient. If broader or more integrated APM is needed, explore OpenTelemetry as a vendor-neutral way to instrument applications, which can then feed data into various backends (including Jaeger, Prometheus, or commercial tools).

## 3. Logging Architecture

Effective log management is crucial for debugging, auditing, and understanding application behavior.

*   **Container Logs:** Kubernetes captures `stdout` and `stderr` streams from all containers running in pods. These logs can be accessed via `kubectl logs <pod-name>`. However, these logs are typically stored on the nodes and may be lost if a pod is deleted or a node fails.

*   **Log Collection & Aggregation:** For persistent and centralized logging, a cluster-level logging agent is recommended.
    *   **Logging Agent:** Deployed as a DaemonSet on each node to collect logs from all pods on that node.
        *   **Fluentd:** A powerful and flexible log collector.
        *   **Fluent Bit:** A lightweight and performant log collector, often preferred for resource efficiency. (Often used with Fluentd or directly with Elasticsearch/Loki).

*   **Storage & Querying Backend:**
    *   **EFK Stack:**
        *   **Elasticsearch:** A distributed search and analytics engine used for storing and indexing logs.
        *   **Fluentd/Fluent Bit:** Collects and ships logs to Elasticsearch.
        *   **Kibana:** A web UI for querying, visualizing, and exploring logs in Elasticsearch.
        *   *Helm charts are available for deploying Elasticsearch and Kibana.*
    *   **Loki & Grafana:**
        *   **Loki:** A horizontally scalable, highly available, multi-tenant log aggregation system inspired by Prometheus. It indexes metadata (labels) about logs rather than the full log content, making it efficient and cost-effective.
        *   **Promtail:** The agent specifically designed for Loki to collect logs and apply labels (often deployed via a Fluent Bit plugin or directly).
        *   **Grafana:** Used for querying and displaying logs from Loki, often alongside metrics from Prometheus, providing a unified observability experience.
        *   *Loki can be simpler to operate and scale for some teams, especially if already using Prometheus and Grafana.*
        *   *Helm charts are available for Loki and Promtail.*

**Recommendation:**
For a new setup, the **Loki & Grafana** stack (with Promtail/Fluent Bit for collection) is often a good starting point due to its operational simplicity and integration with the Prometheus ecosystem. If advanced full-text search capabilities are paramount, the EFK stack is more powerful.

## 4. Monitoring Self-Hosted Stateful Services (NEW & CRITICAL)

Monitoring your self-hosted databases and object storage is critical for stability and performance.

### PostgreSQL

*   **Exporter:** Use a dedicated Prometheus exporter for PostgreSQL metrics. `postgres_exporter` (community-supported) is a common choice. Many PostgreSQL Operators (like CloudNativePG, Crunchy Data) often bundle or make it easy to enable an exporter.
*   **Key Metrics:**
    *   **Connections:** Active connections, max connections, idle connections.
    *   **Query Performance:** Query latency, transaction throughput, error rates.
    *   **Replication Status:** Lag, health of replicas (if using HA setup).
    *   **Resource Usage:** Disk space usage (total, per tablespace, per database), WAL (Write-Ahead Log) size and archive status.
    *   **Cache Performance:** Cache hit rates (buffer cache, index cache).
    *   **Database Health:** Database size, number of locks, deadlocks, slow queries.
    *   **Exporter Health:** Ensure the exporter itself is running and successfully scraping metrics.
*   **Helm/Operator Integration:** Check the documentation for your chosen Helm chart or Operator, as they often provide built-in metrics scraping configurations.

### Redis

*   **Exporter:** Redis itself can expose some metrics, but a dedicated Prometheus exporter like `redis_exporter` is commonly used. Helm charts (e.g., Bitnami's Redis chart) often include an option to enable an exporter. Redis Operators may also provide this.
*   **Key Metrics:**
    *   **Memory Usage:** `used_memory`, `used_memory_rss`, `total_system_memory`, memory fragmentation ratio, evicted keys.
    *   **Clients:** Connected clients, blocked clients.
    *   **Performance:** Commands processed per second (ops/sec), latency (avg/percentiles), cache hit rate (`keyspace_hits`, `keyspace_misses`).
    *   **Persistence:** Status of RDB snapshots and AOF logs (e.g., time since last successful save, AOF rewrite status).
    *   **Replication:** Master/slave status, replication lag (if applicable).
    *   **Errors:** Rejected connections, command errors.

### MinIO

*   **Exporter:** MinIO can expose Prometheus metrics natively on its `/minio/prometheus/metrics` endpoint. Ensure your Prometheus configuration scrapes this endpoint. The official MinIO Helm chart and Operator typically facilitate this.
*   **Key Metrics:**
    *   **Storage Capacity:** Total disk space, used disk space, free disk space per server/pool.
    *   **Network Traffic:** `minio_network_received_bytes_total`, `minio_network_sent_bytes_total`.
    *   **API Requests:** HTTP request rates (e.g., GET, PUT, DELETE) and error rates (e.g., `minio_http_requests_duration_seconds_bucket`).
    *   **Disk Health:** (If MinIO directly manages underlying disks in a distributed setup) I/O errors, disk status.
    *   **Bucket Metrics:** Number of objects, total size of buckets (can be resource-intensive to gather frequently for many buckets).
    *   **Cache Performance:** If using MinIO's caching features.

### Dashboards for Stateful Services

*   **Dedicated Grafana Dashboards:** Create or import pre-built Grafana dashboards specifically for PostgreSQL, Redis, and MinIO. Many exporters have community-provided example dashboards that can be a good starting point.
    *   PostgreSQL dashboards: Search Grafana Labs for "PostgreSQL exporter dashboard".
    *   Redis dashboards: Search for "Redis exporter dashboard".
    *   MinIO dashboards: Search for "MinIO dashboard".

## 5. Alerting

Alerting notifies you of critical issues requiring attention. Alertmanager (part of `kube-prometheus-stack`) is responsible for deduplicating, grouping, and routing alerts from Prometheus to notification channels (e.g., Slack, PagerDuty, email).

**Define Critical Alerts for:**

*   **Cluster Health:**
    *   Node down or not ready.
    *   High CPU/memory/disk pressure on nodes.
    *   Kubernetes components (API server, kubelet) unhealthy or high error rates.
    *   PersistentVolume (PV) errors or running out of space.
*   **Application Performance & Errors:**
    *   High application error rates (e.g., HTTP 5xx errors from API).
    *   High latency for critical application endpoints.
    *   Excessive pod restarts or liveness/readiness probe failures.
    *   Job failures (e.g., `db-migration-job`, `sync-contentful-cronjob` failing consistently).
*   **Stateful Service Issues:**
    *   **PostgreSQL:** Low disk space, high connection count, replication lag, failed backups, exporter down.
    *   **Redis:** High memory usage approaching limit, Redis instance down, persistence failures, exporter down.
    *   **MinIO:** Low disk space, high error rates, MinIO server instance down, exporter issues.
*   **Resource Saturation:**
    *   CPU or memory usage consistently high for critical pods.
    *   Running out of allocatable IP addresses or other finite cluster resources.
*   **Prometheus & Alertmanager Health:**
    *   Alert if Prometheus itself is having trouble scraping targets or if Alertmanager is down.

Develop alert rules in Prometheus (`PrometheusRule` CRDs if using Prometheus Operator). Start with a few key alerts and refine them over time to reduce noise and ensure actionable notifications.I have successfully created the `monitoring-logging-guidance.md` file.

The document covers the following sections as requested:

1.  **Core Monitoring Stack (Prometheus & Grafana):**
    *   Explains the roles of Prometheus and Grafana.
    *   Recommends the `kube-prometheus-stack` Helm chart.
    *   Lists key cluster-level and application pod metrics.

2.  **Application Performance Monitoring (APM):**
    *   Discusses the benefits of APM.
    *   Addresses the existing X-Ray setup and suggests alternatives (Jaeger, OpenTelemetry, commercial tools) if X-Ray integration is insufficient.
    *   Notes the `aws-xray-daemon` sidecar in the API deployment.

3.  **Logging Architecture:**
    *   Explains container logs in Kubernetes.
    *   **Log Collection/Aggregation:** Recommends Fluentd/Fluent Bit.
    *   **Storage/Querying:** Discusses EFK Stack and Loki & Grafana, suggesting Loki for simplicity and integration if suitable.
    *   Mentions using Helm charts for deployment.

4.  **Monitoring Self-Hosted Stateful Services:**
    *   **PostgreSQL:** Recommends `postgres_exporter`, lists key metrics, and notes Operator integration.
    *   **Redis:** Recommends `redis_exporter`, lists key metrics.
    *   **MinIO:** Mentions native Prometheus metrics, lists key metrics.
    *   **Dashboards:** Emphasizes creating dedicated Grafana dashboards for these services.

5.  **Alerting:**
    *   Explains Alertmanager's role.
    *   Suggests critical alerts for cluster health, application errors, resource usage, and stateful service issues.

Pointers to relevant Helm charts and tools are included where appropriate. The content provides comprehensive guidance for setting up monitoring and logging in the Kubernetes environment.
