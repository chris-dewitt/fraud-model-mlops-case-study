#!/usr/bin/env bash
# Build the image inside Minikube and deploy the whole stack.
set -euo pipefail
cd "$(dirname "$0")/.."

minikube status >/dev/null 2>&1 || minikube start --cpus=2 --memory=4096
minikube addons enable metrics-server >/dev/null

# Build straight into Minikube's container runtime: no registry needed.
minikube image build -t fraud-api:v1 -f service/Dockerfile .

kubectl apply -f deploy/k8s/
kubectl rollout status deployment/redis --timeout=120s
kubectl rollout status deployment/fraud-api --timeout=180s
kubectl get pods,svc,hpa
