# Guidance for Refactoring Scheduler Logic for Kubernetes and Argo Workflows

This document outlines the conceptual Python code modifications needed for `common.tasks.LambdaTask` and `packages/workers/scheduler/services.py` to adapt the existing scheduled task functionality from AWS Step Functions and EventBridge to a Kubernetes-native approach using Argo Workflows and NATS/Redis for event dispatch.

---

## 1. `common.tasks.LambdaTask` Modifications

The primary change in `LambdaTask` involves how it handles tasks with a `due_date`. Instead of sending an event to AWS EventBridge to trigger a Step Function, it will now submit a Workflow to Argo Workflows.

### Current Logic (Conceptual)

```python
# common/tasks.py (Simplified)
class LambdaTask:
    def __init__(self, function_name, source, detail_type, event_bus_name=None):
        # ... existing attributes ...
        self.function_name = function_name # Corresponds to target Lambda/worker
        self.source = source
        self.detail_type = detail_type
        self.event_bus_name = event_bus_name # AWS EventBridge event bus name

    def _apply(self, entry):
        # Original: Sends event to AWS EventBridge
        # boto3.client('events').put_events(Entries=[entry], EventBusName=self.event_bus_name)
        # OR
        # Original: Starts a Step Function with the entry as input
        # boto3.client('stepfunctions').start_execution(...)
        pass 

    def apply(self, detail, due_date=None, **kwargs):
        entry = {
            'Source': self.source,
            'DetailType': self.detail_type,
            'Detail': json.dumps(detail),
            # Other fields like Time, Resources might be present
        }
        if due_date:
            # Original logic: prepare entry for Step Function with due_date
            # For example, adding due_date to the detail or a specific field.
            # Then call self._apply(entry_for_step_function)
            pass # This part will change significantly
        else:
            # Original logic: If no due_date, potentially send directly to EventBridge
            # to trigger a Lambda immediately.
            self._apply(entry) # This part will also change

        return entry
```

### Refactored Logic

The `apply` method will be modified:
*   If `due_date` is present, it will construct and submit an Argo Workflow.
*   If `due_date` is NOT present (immediate execution), it will directly publish the event's `Detail` to NATS/Redis.

The `_apply` method, as it relates to AWS EventBridge or Step Functions, will be largely removed or refactored.

```python
# common/tasks.py (Refactored - Conceptual)
import json
import datetime
# from argo_workflows.apis import WorkflowServiceApi # If using Python client
# from argo_workflows.models import WorkflowCreateRequest, Workflow # If using Python client
import subprocess # For kubectl apply
import os

class LambdaTask:
    def __init__(self, function_name, source, detail_type, 
                 # event_bus_name is no longer needed for AWS EventBridge
                 # New parameters for NATS/Redis if direct publishing is done here
                 nats_url=os.getenv("NATS_URL", "nats://nats.nats-io.svc.cluster.local:4222"),
                 redis_host=os.getenv("REDIS_HOST", "redis-master.message-brokers.svc.cluster.local"),
                 redis_port=int(os.getenv("REDIS_PORT", "6379"))
                ):
        self.function_name = function_name # Now represents the target system/logic (e.g., a NATS subject prefix)
        self.source = source
        self.detail_type = detail_type
        self.nats_url = nats_url
        self.redis_host = redis_host
        self.redis_port = redis_port
        # self.argo_client = WorkflowServiceApi() # Initialize Argo client if using Python client

    def _publish_direct(self, detail_payload_json_str):
        """
        Publishes the event detail directly to NATS/Redis for immediate processing.
        This replaces the immediate EventBridge PutEvents call.
        """
        # Logic similar to the refactored scheduler.services.send_event
        # (parse detail_payload_json_str, determine NATS subject/Redis channel, publish)
        # This assumes the 'detail_payload_json_str' is what the target service expects.
        # The 'source' and 'detail_type' are used to construct the channel/subject.
        
        target_subject_or_channel = f"{self.source}.{self.detail_type}" # Example
        
        # Example: Using NATS (requires nats-py client)
        # import asyncio
        # import nats
        # async def nats_publish():
        #     nc = await nats.connect(self.nats_url)
        #     await nc.publish(target_subject_or_channel, detail_payload_json_str.encode())
        #     await nc.close()
        # asyncio.run(nats_publish())
        # print(f"Published directly to NATS subject {target_subject_or_channel}")

        # Example: Using Redis Pub/Sub (requires redis-py client)
        import redis
        r = redis.Redis(host=self.redis_host, port=self.redis_port, db=0)
        r.publish(target_subject_or_channel, detail_payload_json_str)
        print(f"Published directly to Redis channel {target_subject_or_channel}")


    def _submit_argo_workflow(self, due_date_iso, entry_payload_json_str):
        """
        Submits a Workflow to Argo using the 'scheduled-task-workflow' WorkflowTemplate.
        """
        # Option 1: Using kubectl apply (Simpler for CI/CD, less Python dependency)
        workflow_manifest = f"""
apiVersion: argoproj.io/v1alpha1
kind: Workflow
metadata:
  generateName: scheduled-task- # Argo will append a unique suffix
  # namespace: argo # Or your preferred namespace for Argo Workflows
spec:
  workflowTemplateRef:
    name: scheduled-task-workflow # Name of the WorkflowTemplate
  arguments:
    parameters:
    - name: due_date_iso
      value: "{due_date_iso}"
    - name: entry_payload_json
      value: '{entry_payload_json_str}' # Ensure proper quoting/escaping if JSON is complex
"""
        try:
            # Ensure kubectl is configured to point to the correct cluster
            # Use a temporary file or pass via stdin to kubectl apply
            with open("/tmp/temp_workflow.yaml", "w") as f:
                f.write(workflow_manifest)
            subprocess.run(["kubectl", "apply", "-f", "/tmp/temp_workflow.yaml"], check=True)
            print(f"Successfully submitted Argo Workflow for due_date {due_date_iso}")
        except subprocess.CalledProcessError as e:
            print(f"Error submitting Argo Workflow: {e}")
            # Handle error appropriately
        finally:
            if os.path.exists("/tmp/temp_workflow.yaml"):
                os.remove("/tmp/temp_workflow.yaml")

        # Option 2: Using Python argo-workflows-client
        # (More complex setup: client library, Argo server endpoint, auth)
        # wf = Workflow(
        #     metadata={'generateName': 'scheduled-task-'},
        #     spec={
        #         'workflowTemplateRef': {'name': 'scheduled-task-workflow'},
        #         'arguments': {'parameters': [
        #             {'name': 'due_date_iso', 'value': due_date_iso},
        #             {'name': 'entry_payload_json', 'value': entry_payload_json_str}
        #         ]}
        #     }
        # )
        # self.argo_client.create_workflow(namespace='argo', body=WorkflowCreateRequest(workflow=wf))
        # print(f"Successfully submitted Argo Workflow via Python client for due_date {due_date_iso}")


    def apply(self, detail, due_date=None, **kwargs):
        # This 'entry' is what the original Step Function received,
        # and what the 'dispatch-step' in Argo will eventually process.
        entry_for_dispatch = {
            'Source': self.source,
            'DetailType': self.detail_type,
            'Detail': json.dumps(detail), # The actual payload for the target service
            'Time': datetime.datetime.utcnow().isoformat() + "Z", # Add current time
            # Add any other relevant fields from original 'entry' structure if needed by consumers
        }
        entry_payload_json_str = json.dumps(entry_for_dispatch)

        if due_date:
            if isinstance(due_date, datetime.datetime):
                due_date_iso = due_date.isoformat()
            elif isinstance(due_date, str):
                due_date_iso = due_date # Assume already ISO format
            else:
                raise ValueError("due_date must be a datetime object or an ISO format string")
            
            self._submit_argo_workflow(due_date_iso, entry_payload_json_str)
        else:
            # No due_date, publish directly for immediate processing
            self._publish_direct(entry_for_dispatch['Detail']) # Send only the inner Detail

        return entry_for_dispatch # Return the constructed entry for reference or testing

```

---

## 2. `packages/workers/scheduler/services.py` Modifications

The `send_event` function (called by the original `execute_task` Lambda and now by the Argo Workflow's `dispatch-step`) needs to change from publishing to AWS EventBridge to publishing to NATS or Redis. The `schedule_function_invocation` function will be deprecated.

### Current Logic (Conceptual - for `send_event`)

```python
# packages/workers/scheduler/services.py (Simplified)
# Original function was likely part of execute_task handler
def send_event(entry, event_bus_name): # 'entry' is the "final processing event"
    # boto3.client('events').put_events(Entries=[entry], EventBusName=event_bus_name)
    pass
```

### Refactored Logic (`send_event` or new dispatch script)

This logic will now reside in the Python script executed by the `dispatch-step` of the Argo Workflow (e.g., `/app/dispatch_event.py` in the worker image).

```python
# Example: /app/dispatch_event.py in the worker container (for Argo dispatch-step)
import json
import os
import sys
# Option 1: NATS
import asyncio
import nats
# Option 2: Redis
import redis

def main():
    if len(sys.argv) < 2:
        print("Usage: python dispatch_event.py <entry_payload_json_string>", file=sys.stderr)
        sys.exit(1)

    entry_payload_json_str = sys.argv[1]
    
    try:
        entry = json.loads(entry_payload_json_str)
    except json.JSONDecodeError as e:
        print(f"Error decoding JSON payload: {e}", file=sys.stderr)
        sys.exit(1)

    source = entry.get('Source')
    detail_type = entry.get('DetailType')
    detail_payload_str = entry.get('Detail') # This is the actual payload for the target service

    if not all([source, detail_type, detail_payload_str]):
        print("Error: 'Source', 'DetailType', or 'Detail' missing from entry payload.", file=sys.stderr)
        sys.exit(1)

    # Construct NATS subject name or Redis channel name
    # Example: com.example.service.event_name
    target_subject_or_channel = f"{source}.{detail_type}".replace("/", ".").lower() # Sanitize for NATS/Redis

    # --- Option 1: Publish to NATS ---
    nats_url = os.getenv("NATS_URL", "nats://nats.nats-io.svc.cluster.local:4222")
    # Add NATS auth env vars if needed: NATS_USER, NATS_PASSWORD
    
    async def nats_publish():
        try:
            # nc = await nats.connect(nats_url, user=os.getenv("NATS_USER"), password=os.getenv("NATS_PASSWORD"))
            nc = await nats.connect(nats_url) # Simplified connection
            await nc.publish(target_subject_or_channel, detail_payload_str.encode())
            print(f"Event dispatched to NATS subject: {target_subject_or_channel}")
            await nc.flush() # Ensure message is sent before closing
            await nc.close()
        except Exception as e:
            print(f"Error publishing to NATS: {e}", file=sys.stderr)
            sys.exit(1) # Indicate failure to Argo
            
    asyncio.run(nats_publish())

    # --- Option 2: Publish to Redis Pub/Sub ---
    # redis_url_env = os.getenv("REDIS_URL", "redis://redis-master.message-brokers.svc.cluster.local:6379/0")
    # try:
    #     r = redis.from_url(redis_url_env)
    #     r.publish(target_subject_or_channel, detail_payload_str)
    #     print(f"Event dispatched to Redis channel: {target_subject_or_channel}")
    # except Exception as e:
    #     print(f"Error publishing to Redis: {e}", file=sys.stderr)
    #     sys.exit(1) # Indicate failure to Argo

if __name__ == "__main__":
    main()
```

### Deprecation of `schedule_function_invocation`

The `schedule_function_invocation` function, which was responsible for initiating the AWS Step Function execution, is no longer needed in this new model and should be removed or marked as deprecated. The responsibility of scheduling is now handled by `LambdaTask.apply()` submitting an Argo Workflow.

---

## 3. Worker Image for Dispatch (`packages/workers/Dockerfile.k8s`)

The existing `packages/workers/Dockerfile.k8s` (which uses PDM) needs to ensure that the necessary client libraries for NATS (`nats-py`) and/or Redis (`redis-py`) are included in the production dependencies.

**Add to `packages/workers/pyproject.toml` (if not already present):**
```toml
[project.dependencies]
# ... other dependencies
nats-py = "^2.1.0"  # Or appropriate version
redis = "^4.3.0"    # Or appropriate version
```

Then run `pdm lock` and `pdm sync --prod` (or let the Docker build do it).

The Dockerfile also needs to copy the new dispatch script (e.g., `dispatch_event.py`) into the image:
```dockerfile
# packages/workers/Dockerfile.k8s

# ... (existing PDM setup and code copy) ...

# Copy the new dispatch script
COPY packages/workers/scheduler/dispatch_event.py /app/dispatch_event.py 
# Or if it's placed elsewhere:
# COPY dispatch_event.py /app/dispatch_event.py

# Ensure it's executable if needed, though Python scripts usually don't need +x if called with `python ...`
# RUN chmod +x /app/dispatch_event.py 

# CMD is already ["bash"] or similar, which is fine as Argo specifies the command.
```
Place the `dispatch_event.py` script (with the content described above) in a suitable location, for example, `packages/workers/scheduler/dispatch_event.py`.

---

This refactoring moves the scheduled task execution from an AWS-managed service (Step Functions + EventBridge) to a Kubernetes-native solution (Argo Workflows) and the event dispatching from AWS EventBridge to NATS/Redis within the cluster. This approach increases control over the execution environment and can reduce reliance on cloud provider-specific services if desired.
