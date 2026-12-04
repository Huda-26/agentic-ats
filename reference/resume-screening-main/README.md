# ResumeMatch AI

An AI-powered resume screening and matching platform built with a Next.js frontend and a FastAPI backend. The system leverages a Retrieval-Augmented Generation (RAG) pipeline powered by LangChain and HuggingFace to intelligently match candidates to job postings, extract skills, and provide natural language querying over resume data.

---

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [System Architecture](#system-architecture)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
  - [Backend Setup](#backend-setup)
  - [Frontend Setup](#frontend-setup)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [API Reference](#api-reference)
- [Database Schema](#database-schema)
- [Testing](#testing)
- [Deployment](#deployment)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)

---

## Overview

ResumeMatch AI streamlines the hiring process by automating resume analysis and candidate-to-job matching. Recruiters can upload PDF resumes in bulk, define job postings with requirements, and receive AI-generated match scores along with skill summaries. A natural language chat interface allows users to query the resume database conversationally.

---

## Features

**AI and Machine Learning**
- Intelligent resume-to-job matching using LangChain and HuggingFace LLMs
- Automatic skill extraction from PDF resumes using AI inference
- Semantic search over resume content using FAISS vector storage
- Natural language chat interface for querying candidates and jobs

**Resume Processing**
- Multi-file PDF upload with drag-and-drop support
- Automatic text, skill, experience, and education extraction
- Asynchronous background task processing for large batches
- Resume embedding storage for fast semantic retrieval

**Analytics and Reporting**
- Dashboard overview of jobs, resumes, matches, and scores
- Skills distribution across all uploaded candidates
- Match score analytics with high, medium, and low categorization
- Hiring trends over time
- Data export in JSON and CSV formats

**Job Management**
- Create and manage job postings with titles, descriptions, and skill requirements
- View all resumes matched to each job posting
- AI-generated match scores on a 0 to 100 scale
- One-click bulk matching of all resumes to a specific job

**Security**
- JWT-based authentication with OAuth2 password bearer flow
- Bcrypt password hashing
- Per-user data isolation
- CORS middleware configured for frontend integration

**User Interface**
- Responsive layout supporting mobile, tablet, and desktop
- Dark mode support
- Glassmorphism design with smooth transitions
- Global search across candidates and job postings

---

## System Architecture

```
+-------------------------------------------------------------+
|                     Frontend (Next.js)                      |
|  Landing Page | Dashboard | Upload | Analytics | Settings   |
+------------------------+------------------------------------+
                         | HTTP / REST API (Axios)
+------------------------v------------------------------------+
|                    Backend (FastAPI)                        |
|  +-------------------------------------------------------+  |
|  |   Routers: Auth, Jobs, Resumes, Analytics, Chat      |  |
|  +------------------------+------------------------------+  |
|  +------------------------v------------------------------+  |
|  |   Services: RAG Pipeline (LangChain + HuggingFace)   |  |
|  +------------------------+------------------------------+  |
|  +------------------------v------------------------------+  |
|  |   Database: PostgreSQL + SQLAlchemy ORM              |  |
|  |   Vector Store: FAISS                                |  |
|  +-------------------------------------------------------+  |
+-------------------------------------------------------------+
```

---

## Tech Stack

### Frontend

| Technology          | Version  | Purpose                        |
|---------------------|----------|--------------------------------|
| Next.js             | 15       | React framework with app router |
| React               | 18       | UI rendering                   |
| TypeScript          | 5.0      | Type safety                    |
| Tailwind CSS        | Latest   | Utility-first styling          |
| Zustand             | Latest   | State management               |
| TanStack Query      | Latest   | Server state and data fetching |
| Axios               | Latest   | HTTP client                    |
| Recharts            | Latest   | Analytics charts               |
| React Dropzone      | Latest   | File upload interface          |
| Lucide React        | Latest   | Icon library                   |

### Backend

| Technology                        | Version   | Purpose                          |
|-----------------------------------|-----------|----------------------------------|
| FastAPI                           | 0.115.0   | Python web framework             |
| SQLAlchemy                        | 2.0.35    | Database ORM                     |
| PostgreSQL                        | 12+       | Relational database              |
| LangChain                         | 0.3.7     | RAG pipeline orchestration       |
| HuggingFace Transformers          | Latest    | LLM inference (Gemma 3 / Phi-3)  |
| Sentence Transformers             | Latest    | Text embeddings (all-mpnet-base) |
| FAISS                             | Latest    | Vector similarity search         |
| PyPDF                             | Latest    | PDF text extraction              |
| python-jose                       | Latest    | JWT token generation             |
| passlib                           | Latest    | Password hashing with bcrypt     |
| Pydantic Settings                 | Latest    | Type-safe configuration          |

---

## Project Structure

```
resume-screening/
|-- backend/
|   |-- app/
|   |   |-- main.py              # FastAPI application, middleware, router registration
|   |   |-- config.py            # Pydantic settings and environment configuration
|   |   |-- database.py          # SQLAlchemy engine and session setup
|   |   |-- models.py            # Database models (User, Job, Resume, Match, Skill)
|   |   |-- schemas.py           # Pydantic request and response schemas
|   |   |-- auth.py              # JWT authentication and user dependency helpers
|   |   |-- routers/
|   |   |   |-- auth.py          # Authentication endpoints
|   |   |   |-- jobs.py          # Job management endpoints
|   |   |   |-- resumes.py       # Resume upload and processing endpoints
|   |   |   |-- analytics.py     # Analytics and statistics endpoints
|   |   |   |-- chat.py          # RAG-powered chat endpoints
|   |   |   |-- search.py        # Global search endpoint
|   |   |   |-- notifications.py # Notification endpoints
|   |   |   |-- ranked_resumes.py# Ranked resume pipeline endpoint
|   |   |   |-- favorites.py     # Favorites management endpoint
|   |   |   |-- jd_generator.py  # Job description generation endpoint
|   |   |-- services/
|   |       |-- rag_service.py   # RAG pipeline: embeddings, FAISS, LLM, matching
|   |-- uploads/                 # Uploaded resume files (auto-created)
|   |-- vector_stores/           # FAISS vector indexes (auto-created)
|   |-- requirements.txt         # Python dependencies
|   |-- setup.py                 # Environment and database setup wizard
|   |-- .env.example             # Environment variable template
|   |-- README.md                # Backend-specific documentation
|
|-- frontend/
|   |-- app/                     # Next.js app router pages
|   |   |-- page.tsx             # Landing page
|   |   |-- layout.tsx           # Root layout with providers
|   |   |-- globals.css          # Global styles and CSS variables
|   |   |-- dashboard/           # Dashboard page
|   |   |-- upload/              # Resume upload page
|   |   |-- analytics/           # Analytics dashboard
|   |   |-- settings/            # User settings page
|   |-- components/              # Reusable UI components
|   |-- lib/
|   |   |-- api.ts               # Axios API client and typed request functions
|   |   |-- utils.ts             # Helper utilities
|   |   |-- translations.ts      # Multi-language string constants
|   |-- public/                  # Static assets
|   |-- next.config.js           # Next.js configuration
|   |-- tailwind.config.ts       # Tailwind CSS configuration
|   |-- package.json             # Node.js dependencies
|
|-- start_all.sh                 # Script to start both services
|-- stop_all.sh                  # Script to stop both services
|-- generate_architecture_diagram.py  # Architecture diagram generator
|-- system_architecture_diagram.png   # System architecture diagram
|-- BACKEND_SUMMARY.md           # Detailed backend API documentation
|-- QUICK_START.md               # Quick start and usage guide
|-- README.md                    # This file
```

---

## Prerequisites

Ensure the following are installed before proceeding:

- Python 3.9 or higher
- Node.js 18 or higher and npm
- PostgreSQL 12 or higher
- A HuggingFace API token with read access (obtain from https://huggingface.co/settings/tokens)

---

## Installation

### Backend Setup

1. Navigate to the backend directory:

   ```bash
   cd backend
   ```

2. Create and activate a Python virtual environment:

   ```bash
   python3 -m venv venv
   source venv/bin/activate       # On Windows: venv\Scripts\activate
   ```

3. Install Python dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Copy the environment variable template and configure it:

   ```bash
   cp .env.example .env
   ```

   Edit `.env` and provide the required values:

   ```env
   DATABASE_URL=postgresql://user:password@localhost:5432/resumematch
   SECRET_KEY=your-secret-key-here
   HUGGINGFACEHUB_API_TOKEN=your_huggingface_token_here
   ```

5. Create the PostgreSQL database:

   ```bash
   createdb resumematch
   ```

6. Start the backend server. Database tables are created automatically on first startup:

   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

### Frontend Setup

1. Navigate to the frontend directory:

   ```bash
   cd frontend
   ```

2. Install Node.js dependencies:

   ```bash
   npm install
   ```

3. Create a local environment file:

   ```bash
   cp .env.example .env.local
   ```

   Configure the backend URL:

   ```env
   NEXT_PUBLIC_API_URL=http://localhost:8000
   ```

4. Start the development server:

   ```bash
   npm run dev
   ```

   The frontend will be available at http://localhost:3000.

---

## Configuration

### Backend Environment Variables (`.env`)

| Variable                    | Description                                        | Default                    |
|-----------------------------|----------------------------------------------------|----------------------------|
| `DATABASE_URL`              | PostgreSQL connection string                       | Required                   |
| `SECRET_KEY`                | JWT signing secret key                             | Required                   |
| `HUGGINGFACEHUB_API_TOKEN`  | HuggingFace API token for LLM inference            | Required                   |
| `ALGORITHM`                 | JWT signing algorithm                              | `HS256`                    |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT token expiry in minutes                      | `30`                       |
| `ENVIRONMENT`               | Deployment environment (`development`/`production`) | `development`             |
| `EMBEDDING_MODEL`           | Sentence transformer model for embeddings          | `all-mpnet-base-v2`        |
| `RERANKER_MODEL`            | Cross-encoder model for reranking                  | `ms-marco-MiniLM-L-6-v2`  |
| `LLM_REPO_ID`               | HuggingFace model ID for LLM inference             | `google/gemma-3-270m-it`   |
| `MAX_FILE_SIZE_MB`          | Maximum resume upload size in megabytes            | `10`                       |
| `UPLOAD_DIR`                | Directory for storing uploaded resume files        | `./uploads`                |
| `VECTOR_STORE`              | Vector store backend                               | `faiss`                    |

### Frontend Environment Variables (`.env.local`)

| Variable               | Description                          |
|------------------------|--------------------------------------|
| `NEXT_PUBLIC_API_URL`  | Base URL of the backend API          |

> **Security Notice:** Never commit credentials or API tokens to version control. Use environment variables and exclude `.env` files via `.gitignore`.

---

## Running the Application

### Development

Start both services simultaneously using the provided shell script:

```bash
chmod +x start_all.sh
./start_all.sh
```

Or start each service individually:

```bash
# Terminal 1 - Backend
cd backend
source venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2 - Frontend
cd frontend
npm run dev
```

### Service Endpoints

| Service          | URL                              |
|------------------|----------------------------------|
| Frontend         | http://localhost:3000            |
| Backend API      | http://localhost:8000            |
| Swagger UI       | http://localhost:8000/api/docs   |
| ReDoc            | http://localhost:8000/api/redoc  |
| Health Check     | http://localhost:8000/health     |

---

## API Reference

The API exposes 31 endpoints across six functional groups. Full interactive documentation is available at http://localhost:8000/api/docs.

### Authentication (`/api/v1/auth`)

| Method | Endpoint    | Description                    |
|--------|-------------|--------------------------------|
| POST   | `/register` | Create a new user account      |
| POST   | `/login`    | Authenticate and receive JWT   |
| GET    | `/me`       | Retrieve current user details  |

### Jobs (`/api/v1/jobs`)

| Method | Endpoint                        | Description                          |
|--------|---------------------------------|--------------------------------------|
| POST   | `/`                             | Create a new job posting             |
| GET    | `/`                             | List all job postings with filters   |
| GET    | `/{job_id}`                     | Retrieve a specific job              |
| PUT    | `/{job_id}`                     | Update a job posting                 |
| DELETE | `/{job_id}`                     | Delete a job posting                 |
| GET    | `/{job_id}/matches`             | Get all matches for a job            |
| POST   | `/{job_id}/match/{resume_id}`   | Match a single resume to a job       |
| POST   | `/{job_id}/match-all`           | Match all resumes to a job           |

### Resumes (`/api/v1/resumes`)

| Method | Endpoint                        | Description                          |
|--------|---------------------------------|--------------------------------------|
| POST   | `/upload`                       | Upload one or more PDF resumes       |
| POST   | `/upload-and-rank`              | Upload and rank resumes for a job    |
| GET    | `/`                             | List all resumes with filters        |
| GET    | `/{resume_id}`                  | Retrieve a specific resume           |
| DELETE | `/{resume_id}`                  | Delete a resume                      |
| GET    | `/{resume_id}/matches`          | Get all matches for a resume         |

### Analytics (`/api/v1/analytics`)

| Method | Endpoint                        | Description                          |
|--------|---------------------------------|--------------------------------------|
| GET    | `/dashboard`                    | Dashboard statistics overview        |
| GET    | `/skills`                       | Top skills distribution              |
| GET    | `/matches`                      | Match score analytics                |
| GET    | `/jobs/{job_id}/stats`          | Statistics for a specific job        |
| GET    | `/trends`                       | Hiring trends over time              |
| GET    | `/export`                       | Export analytics as JSON or CSV      |

### Chat (`/api/v1/chat`)

| Method | Endpoint                            | Description                          |
|--------|-------------------------------------|--------------------------------------|
| POST   | `/query`                            | General natural language query       |
| POST   | `/ask-resume/{resume_id}`           | Query a specific resume              |
| POST   | `/compare-resumes`                  | Compare multiple resumes             |
| POST   | `/analyze-job/{job_id}`             | Analyze a job posting                |
| POST   | `/suggest-questions/{resume_id}`    | Get suggested interview questions    |

### Search (`/api/v1/search`)

| Method | Endpoint | Description                              |
|--------|----------|------------------------------------------|
| GET    | `/`      | Global search across jobs and candidates |

---

## Database Schema

The database contains five tables managed by SQLAlchemy:

| Table     | Key Columns                                                                         |
|-----------|-------------------------------------------------------------------------------------|
| `users`   | `id`, `email`, `username`, `hashed_password`, `full_name`, `company`, `is_active`  |
| `jobs`    | `id`, `user_id`, `title`, `description`, `requirements`, `location`, `status`      |
| `resumes` | `id`, `user_id`, `job_id`, `candidate_name`, `file_path`, `extracted_skills`, `text_content` |
| `matches` | `id`, `job_id`, `resume_id`, `match_score`, `skills_match`, `summary`              |
| `skills`  | `id`, `name`, `category`, `count`                                                   |

---

## Testing

### Automated Backend Test Suite

```bash
cd backend
source venv/bin/activate
python test_api.py
```

The test script validates the following endpoints:

- Health check
- User registration and login
- Job creation and retrieval
- Analytics dashboard
- Chat query

### Manual Testing via Swagger UI

1. Open http://localhost:8000/api/docs in your browser.
2. Click the **Authorize** button.
3. Enter your bearer token in the format: `Bearer YOUR_ACCESS_TOKEN`.
4. Execute any endpoint interactively.

### Example curl Requests

Register a user:

```bash
curl -X POST "http://localhost:8000/api/v1/auth/register" \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "username": "johndoe", "password": "secure123", "full_name": "John Doe"}'
```

Log in and retrieve token:

```bash
curl -X POST "http://localhost:8000/api/v1/auth/login" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=user@example.com&password=secure123"
```

Upload resumes:

```bash
curl -X POST "http://localhost:8000/api/v1/resumes/upload" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -F "files=@resume.pdf" \
  -F "job_id=1"
```

---

## Deployment

### Backend (Production)

```bash
# Using Uvicorn with multiple workers
uvicorn app.main:app --workers 4 --host 0.0.0.0 --port 8000

# Using Gunicorn with Uvicorn workers
gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

Set `ENVIRONMENT=production` in your `.env` file to enforce strict CORS origin checking and disable demo mode.

### Frontend (Production)

```bash
npm run build
npm start
```

### Docker

```bash
docker-compose up -d
```

### Production Checklist

- Set strong, randomly generated values for `SECRET_KEY`
- Set `ENVIRONMENT=production` and `CORS_ALLOW_ALL_LOCALHOST=False`
- Configure `CORS_ORIGINS` with your production domain
- Enable HTTPS via a reverse proxy such as Nginx
- Configure automated PostgreSQL backups
- Use a process manager such as systemd or supervisord

---

## Troubleshooting

**Database connection errors**

```bash
# Verify PostgreSQL is running
systemctl status postgresql

# Restart PostgreSQL
sudo systemctl restart postgresql

# Test connection manually
psql -U your_user -d resumematch
```

**HuggingFace API errors**

- Confirm the token is correctly set in `.env`
- Ensure the token has read access at https://huggingface.co/settings/tokens

**Python import errors**

```bash
pip install -r requirements.txt --upgrade
pip cache purge
```

**Port conflicts**

```bash
# Identify the process using port 8000
lsof -i :8000

# Terminate the process
kill -9 PID
```

**Resume upload failures**

- Ensure the file is a valid PDF
- Confirm the file size is below the `MAX_FILE_SIZE_MB` threshold
- Check that the `uploads/` directory exists and has write permissions

---

## Contributing

Contributions are welcome. Please follow the steps below:

1. Fork the repository.
2. Create a feature branch: `git checkout -b feature/your-feature-name`
3. Commit your changes with a descriptive message: `git commit -m "Add your feature description"`
4. Push to the branch: `git push origin feature/your-feature-name`
5. Open a pull request against the `main` branch.

Please ensure all changes are tested and that the backend test suite passes before submitting a pull request.

---

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.

---

## Acknowledgments

- [FastAPI](https://fastapi.tiangolo.com/) - High-performance Python web framework
- [Next.js](https://nextjs.org/) - React framework for production applications
- [LangChain](https://www.langchain.com/) - Framework for LLM application development
- [HuggingFace](https://huggingface.co/) - Open-source AI model hosting
- [FAISS](https://github.com/facebookresearch/faiss) - Efficient vector similarity search
- [PostgreSQL](https://www.postgresql.org/) - Robust open-source relational database
- [Tailwind CSS](https://tailwindcss.com/) - Utility-first CSS framework
