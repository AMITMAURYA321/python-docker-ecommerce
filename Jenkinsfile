pipeline {
    agent any

    environment {
        DOCKER_IMAGE = 'amit8192/python-docker-ecommerce'
        IMAGE_TAG = "${BUILD_NUMBER}"
    }

    stages {

        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Docker Login') {
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'DOCKER_CI_DC',
                        usernameVariable: 'DOCKER_USERNAME',
                        passwordVariable: 'DOCKER_PASSWORD'
                    )
                ]) {
                    sh '''
                        echo "$DOCKER_PASSWORD" | docker login \
                        -u "$DOCKER_USERNAME" \
                        --password-stdin
                    '''
                }
            }
        }

        stage('Verify Docker') {
            steps {
                sh 'docker --version'
                sh 'docker ps'
            }
        }

        stage('Build Docker Image') {
            steps {
                sh 'docker build -t ${DOCKER_IMAGE}:${IMAGE_TAG} ./backend'
            }
        }

        stage('Trivy Scan') {
            steps {
                sh '''
                    if command -v trivy >/dev/null 2>&1; then
                        trivy image --severity HIGH,CRITICAL --exit-code 0 ${DOCKER_IMAGE}:${IMAGE_TAG}
                    else
                        echo "Trivy not installed on agent; skipping scan"
                    fi
                '''
            }
        }

        stage('Push to Docker Hub') {
            steps {
                sh 'docker push ${DOCKER_IMAGE}:${IMAGE_TAG}'
            }
        }

        stage('Deploy to Production') {
            steps {
                sh '''
                    docker pull ${DOCKER_IMAGE}:${IMAGE_TAG}

                    export IMAGE_TAG=${IMAGE_TAG}

                    docker compose \
                      --env-file .env \
                      -f docker-compose.prod.yml \
                      up -d backend

                    curl -f --retry 10 --retry-delay 3 --retry-all-errors http://localhost:8082/health
                '''
            }
        }
    }

    post {
        always {
            sh 'docker logout || true'
        }
    }
}
