# Python E-Commerce Project using Docker and Jenkins

## About the Project

I created this project to learn how to run a Python application using Docker and how to automate its deployment using Jenkins.

The application is built using Flask and MySQL. I used Docker Compose to run the backend, database, and Nginx together. I also configured Jenkins to build Docker images, scan them using Trivy, push them to Docker Hub, and deploy the application.

## Project Architecture

```mermaid
flowchart TD
    A["User"] --> B["Nginx"]
    B --> C["Flask Backend"]
    C --> D[("MySQL Database")]
    D --> E[("Docker Volume")]
```

### How it works

* Nginx receives requests and forwards them to the backend.
* Flask handles the API requests.
* MySQL stores the product data.
* Docker Volume keeps database data persistent.
* Docker Compose manages the containers.

## Technologies Used

* Python and Flask
* MySQL
* Docker and Docker Compose
* Nginx
* Jenkins
* Git and GitHub
* Docker Hub
* Trivy
* Linux

## What I Did in This Project

### 1. Created the Flask Application

I created a simple REST API for managing products.

The application supports:

* Getting all products
* Adding a new product
* Updating a product
* Deleting a product
* Checking application and database health

### 2. Connected MySQL

I connected the Flask application to a MySQL database to store product information.

I used environment variables for database configuration instead of hardcoding the database settings in the application.

### 3. Created a Dockerfile

I wrote a Dockerfile to build an image for the Python application.

I used a Python slim base image, installed the required packages, copied the application files, and configured the container to run as a non-root user.

I also added a health check to check whether the application is responding.

### 4. Used Docker Compose

I created Docker Compose configurations to run the backend, MySQL, and Nginx together.

This made it easier to start, stop, and manage the application services.

### 5. Configured Docker Networking and Volumes

I configured a Docker network so that the containers could communicate with each other.

I also used a named volume for MySQL to keep database data persistent when the container is recreated.

### 6. Configured Nginx

I configured Nginx as a reverse proxy.

Requests received by Nginx are forwarded to the Flask backend. In my production setup, Nginx is exposed on port `8082`.

### 7. Created a Production Compose File

I created a separate `docker-compose.prod.yml` file for production-style deployment.

It includes restart policies, health checks, resource limits, and a security option for the backend container.

### 8. Set Up Jenkins CI/CD

I created a `Jenkinsfile` to automate the build and deployment process.

The pipeline performs these steps:


```mermaid
flowchart TD
    A["GitHub Push"] --> B["Jenkins Webhook"]
    B --> C["Checkout Code"]
    C --> D["Build Docker Image"]
    D --> E["Trivy Scan"]
    E --> F["Push to Docker Hub"]
    F --> G["Deploy with Docker Compose"]
    G --> H["Health Check"]
```

I configured a GitHub webhook so that pushing changes to the repository could trigger the Jenkins pipeline automatically. I used ngrok during testing to make my local Jenkins server reachable through a temporary public URL.

### 9. Added Trivy Image Scanning

I added a Trivy stage to scan the Docker image for HIGH and CRITICAL vulnerabilities before pushing it to Docker Hub.

The scan currently reports vulnerabilities without automatically failing the pipeline.

### 10. Pushed Images to Docker Hub

Jenkins builds the backend image and pushes it to my Docker Hub repository:

`amit8192/python-docker-ecommerce`

I used Jenkins credentials for Docker Hub authentication.

### 11. Deployed and Tested the Application

The pipeline pulls the Docker image and deploys the backend using Docker Compose.

I checked the application using the health endpoint:

```bash
curl http://localhost:8082/health
```

The endpoint checks the application and database connection.

### 12. Cleaned Up Docker Resources

I practised cleaning up stopped containers, dangling images, and unused build cache.

I avoided removing database volumes because they can contain important persistent data.

## API Endpoints

| Method | Endpoint         | Purpose                               |
| ------ | ---------------- | ------------------------------------- |
| GET    | `/`              | Check the application response        |
| GET    | `/health`        | Check application and database health |
| GET    | `/products`      | Get products                          |
| POST   | `/products`      | Add a product                         |
| PUT    | `/products/<id>` | Update a product                      |
| DELETE | `/products/<id>` | Delete a product                      |

## Project Structure

```text
python-docker-ecommerce/
├── backend/
│   ├── app.py
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .dockerignore
├── db/
│   └── init.sql
├── nginx/
│   ├── Dockerfile
│   └── nginx.conf
├── docker-compose.yml
├── docker-compose.prod.yml
├── render.yaml
├── Jenkinsfile
├── .env.example
├── .gitignore
└── .env
```

The `.env` file contains local configuration and is not committed to GitHub.

## Quick Start (Local Docker Compose)

```bash
cp .env.example .env
# Edit .env with your passwords
docker compose up --build -d
curl http://localhost:8082/health
```

For production-style deployment with `docker-compose.prod.yml`, create the external volume once first:

```bash
docker volume create ecommerce-mysql-data
docker compose --env-file .env -f docker-compose.prod.yml up -d
```

## Deploy on Render (Free Tier)

Render hosts the backend Docker container; pair it with a free MySQL-compatible database (for example, TiDB Cloud Starter or Raff):

1. Push this repository to GitHub.
2. In Render, create a new **Blueprint** (uses `render.yaml`) or a **Web Service** (`Docker`, Root Directory: `backend`, Health Check Path: `/health`).
3. Set the database environment variables:
   - `MYSQL_HOST`
   - `MYSQL_PORT` (e.g. `4000` for TiDB Cloud Starter, `3306` for standard MySQL)
   - `MYSQL_USER`
   - `MYSQL_PASSWORD`
   - `MYSQL_DATABASE`
   - `MYSQL_SSL=true` (recommended for managed cloud databases)
4. Deploy — Gunicorn binds automatically to Render's `PORT` and the `products` table is created automatically on first request.

## What I Learned

While working on this project, I learned how to:

* Containerize a Python application.
* Connect Flask with MySQL.
* Use Docker Compose to manage multiple containers.
* Configure Docker networking and persistent volumes.
* Set up Nginx as a reverse proxy.
* Create a Jenkins pipeline.
* Trigger builds using GitHub webhooks.
* Build and push Docker images to Docker Hub.
* Scan images using Trivy.
* Deploy an application using Docker Compose.
* Check application health and clean up unused Docker resources.

## Future Improvements

I plan to improve this project by adding automated tests, monitoring, HTTPS, deployment rollback, and Kubernetes support.

* GitHub Repository: [python-docker-ecommerce](https://github.com/AMITMAURYA321/python-docker-ecommerce)
* Docker Hub: [python-docker-ecommerce](https://hub.docker.com/r/amit8192/python-docker-ecommerce)
