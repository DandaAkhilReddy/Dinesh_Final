# Kubernetes Deployment Guide

This guide explains how to deploy the Nimble WebRTC/WebTransport server to Kubernetes using local development clusters.

## Prerequisites

- **Docker** installed and running
- **kubectl** installed and configured
- **OpenSSL** for certificate generation (see main README for installation)
- One of: minikube, kind, k3s, or microk8s

## Quick Start with Minikube

### 1. Start Minikube

```bash
# Start minikube with sufficient resources
minikube start --cpus=2 --memory=4096

# Enable required addons
minikube addons enable ingress
```

### 2. Build Docker Image

```bash
# Point docker to minikube's docker daemon
eval $(minikube docker-env)

# Build the image (from project root)
cd nimble-challenge
docker build -t nimble-challenge:latest -f docker/Dockerfile .
```

### 3. Generate TLS Certificates

**Important**: Certificates must be generated before creating the Kubernetes secret.

**Windows:**

```bash
scripts\generate_certs.bat
```

**Linux/macOS:**

```bash
chmod +x scripts/generate_certs.sh
./scripts/generate_certs.sh
```

Or manually:

```bash
mkdir -p certs
openssl req -x509 -newkey rsa:4096 \
  -keyout certs/key.pem \
  -out certs/cert.pem \
  -days 365 -nodes \
  -subj "/CN=localhost"
```

### 4. Create Kubernetes Secret for TLS

The secret stores the TLS certificate and private key. The deployment expects files named `tls.crt` and `tls.key`.

```bash
# Create the namespace first
kubectl create namespace nimble-challenge

# Create the secret from certificate files
# Note: kubectl automatically renames the files to tls.crt and tls.key
kubectl create secret tls nimble-tls \
  --cert=certs/cert.pem \
  --key=certs/key.pem \
  -n nimble-challenge
```

**Verify the secret was created:**

```bash
kubectl get secret nimble-tls -n nimble-challenge -o yaml
```

### 5. Deploy to Kubernetes

```bash
# Apply all manifests
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml

# Or apply all at once
kubectl apply -f k8s/

# Check deployment status
kubectl get pods -n nimble-challenge
kubectl get services -n nimble-challenge
```

**Wait for pod to be ready:**

```bash
kubectl wait --for=condition=ready pod -l app=nimble-server -n nimble-challenge --timeout=60s
```

### 6. Access the Application

```bash
# Get the service URL
minikube service nimble-server -n nimble-challenge --url

# Or use port forwarding
kubectl port-forward svc/nimble-server 4433:4433 -n nimble-challenge
```

Then open `https://localhost:4433` in Chrome or Edge.

**Important**: You'll need to accept the self-signed certificate in your browser.

## Using Kind (Kubernetes in Docker)

### 1. Create Cluster

```bash
# Create cluster with port mapping
cat <<EOF | kind create cluster --config=-
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
- role: control-plane
  extraPortMappings:
  - containerPort: 30433
    hostPort: 4433
    protocol: TCP
  - containerPort: 30433
    hostPort: 4433
    protocol: UDP
EOF
```

### 2. Load Docker Image

```bash
# Build image
docker build -t nimble-challenge:latest -f docker/Dockerfile .

# Load into kind
kind load docker-image nimble-challenge:latest
```

### 3. Deploy

Follow steps 3-5 from the Minikube guide above.

### 4. Access

Open `https://localhost:4433` directly (kind maps ports to host).

## Using K3s

### 1. Install K3s

```bash
curl -sfL https://get.k3s.io | sh -
```

### 2. Configure kubectl

```bash
mkdir -p ~/.kube
sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
sudo chown $USER ~/.kube/config
```

### 3. Import Image

```bash
# Build and save image
docker build -t nimble-challenge:latest -f docker/Dockerfile .
docker save nimble-challenge:latest | sudo k3s ctr images import -
```

### 4. Deploy

Follow steps 3-5 from the Minikube guide.

## Using MicroK8s

### 1. Install MicroK8s

```bash
sudo snap install microk8s --classic
microk8s enable dns storage
```

### 2. Build Image in MicroK8s

```bash
# Build and export image
docker build -t nimble-challenge:latest -f docker/Dockerfile .
docker save nimble-challenge:latest -o nimble-challenge.tar

# Import into microk8s
microk8s ctr image import nimble-challenge.tar
```

### 3. Deploy

```bash
# Use microk8s kubectl
microk8s kubectl apply -f k8s/
```

## Configuration

### Environment Variables

Modify `k8s/configmap.yaml` to change server settings:

| Variable | Default | Description |
|----------|---------|-------------|
| `SERVER_HOST` | `0.0.0.0` | Server bind address |
| `SERVER_PORT` | `4433` | Server port |
| `VIDEO_FPS` | `30` | Frame rate |
| `VIDEO_WIDTH` | `640` | Video width |
| `VIDEO_HEIGHT` | `480` | Video height |
| `VIDEO_BITRATE` | `1000000` | H.264 bitrate |
| `BALL_RADIUS` | `20` | Ball size |
| `BALL_VELOCITY_X` | `5.0` | Horizontal speed |
| `BALL_VELOCITY_Y` | `3.0` | Vertical speed |

### Resource Limits

Modify `k8s/deployment.yaml` to adjust CPU/memory:

```yaml
resources:
  requests:
    cpu: "200m"
    memory: "256Mi"
  limits:
    cpu: "1000m"
    memory: "512Mi"
```

## Update Deployment

To update the application with new code:

```bash
# Rebuild image
docker build -t nimble-challenge:latest -f docker/Dockerfile .

# Restart deployment to pull new image
kubectl rollout restart deployment/nimble-server -n nimble-challenge

# Watch rollout status
kubectl rollout status deployment/nimble-server -n nimble-challenge
```

## Rollback

If something goes wrong:

```bash
# View rollout history
kubectl rollout history deployment/nimble-server -n nimble-challenge

# Rollback to previous version
kubectl rollout undo deployment/nimble-server -n nimble-challenge

# Rollback to specific revision
kubectl rollout undo deployment/nimble-server -n nimble-challenge --to-revision=2
```

## Troubleshooting

### View Logs

```bash
kubectl logs -f deployment/nimble-server -n nimble-challenge
```

### Check Pod Status

```bash
kubectl describe pod -l app=nimble-server -n nimble-challenge
```

### Check Events

```bash
kubectl get events -n nimble-challenge --sort-by='.lastTimestamp'
```

### Restart Deployment

```bash
kubectl rollout restart deployment/nimble-server -n nimble-challenge
```

### Debug Networking

```bash
# Test connectivity from inside the cluster
kubectl run -it --rm debug --image=alpine --restart=Never -n nimble-challenge -- sh

# Inside pod:
apk add curl
curl -k https://nimble-server:4433
```

**Note**: `nimble-server` is the Kubernetes service DNS name within the cluster.

### Certificate Issues

If the pod fails to start with certificate errors:

```bash
# Check secret exists
kubectl get secret nimble-tls -n nimble-challenge

# View secret contents (base64 encoded)
kubectl get secret nimble-tls -n nimble-challenge -o jsonpath='{.data}'

# Recreate secret if needed
kubectl delete secret nimble-tls -n nimble-challenge
kubectl create secret tls nimble-tls \
  --cert=certs/cert.pem \
  --key=certs/key.pem \
  -n nimble-challenge
```

## Cleanup

```bash
# Delete all resources
kubectl delete namespace nimble-challenge

# Or delete individual resources
kubectl delete -f k8s/
```

## Production Considerations

1. **TLS Certificates**: Use proper certificates from a CA (Let's Encrypt, etc.)
2. **Load Balancer**: Use cloud provider's load balancer for production
3. **Horizontal Pod Autoscaling**: Consider HPA for multiple replicas
4. **Persistent Storage**: If needed for session data
5. **Network Policies**: Restrict pod-to-pod communication
6. **Resource Quotas**: Set namespace-level limits
7. **Monitoring**: Add Prometheus metrics and Grafana dashboards
8. **Logging**: Integrate with centralized logging (ELK, Loki)
