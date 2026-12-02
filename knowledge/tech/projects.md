# **Technical Project Documentation: Active & Proposed Systems**

Google Developer Group on Campus BME — Tech Team Architecture & Management Guide

# **1\. Tech Team Engineering Overview**

The Tech Team at Google Developer Group on Campus BME operates as an enterprise-simulated software organization. We build internal workflow automation tools, student-facing academic utilities, and data infrastructure to serve the BME community. All projects follow structured software engineering practices, strictly utilizing git branching flows, pull request peer reviews, continuous integration, and containerized deployment.

## **Technical Ecosystem Summary**

| Project Name | Category | Status | Tech Stack | Lead / Maintainers |
| :---- | :---- | :---- | :---- | :---- |
| GDG BME Official Website | Core Platform | Active | Java 21, Spring Boot 3, PostgreSQL, Flyway, Next.js, Vercel | Islam Nizami, Aykhan Tanirverdiyev |
| VIK AI Chatbot | AI / RAG System | Active | Python, FastAPI, FAISS/Chroma, Cohere Reranker, Gemini/GPT-4 | Iskender Imanaliev, Amr Eladly |
| GDSCommander | DevOps / Discord Bot | Active | Python 3, Discord.py, Docker, SQLite, Superthread API, n8n | Prithul Iqbal Samin, Hanna Qumsiyeh |
| Certificate Generator | Workflow Automation | Active | Python, Pillow, Pandas, Gmail API, Google Drive API | Ahmad Assi, Kameel Baqain |
| CV ATS Checker | Web Service | Proposed | Next.js, Tailwind CSS, Spring Boot 3, PyMuPDF, python-docx | Ahmad Assi |
| myBME Student Portal | Student Utility | Proposed | Django, Python, React, Tailwind CSS, PostgreSQL, Swagger | Daniel Peelen, Ali Efe Kaçal |
| Flarelytics | Telemetry / Analytics | Proposed | JavaScript, HTML5 Canvas, REST API | Tech Team Core |

# **2\. Detailed Specifications of Active Projects**

## **2.1 GDG on Campus BME Official Website & Backend**

The GDG on Campus BME Website migrates legacy static HTML/JS array configurations into a dynamic, database-backed platform powered by a Spring Boot API, Vercel-hosted frontend, and Supabase PostgreSQL.

### **Tech Stack Breakdown**

* **Backend Framework**: Spring Boot 3 running Java 21 with Spring Web, Spring Data JPA, Spring Security, and Validation.  
* **Database & Migrations**: Managed PostgreSQL hosted on Supabase, structured via Flyway database migration scripts.  
* **Authentication & Security**: JWT-based admin authentication, BCrypt password hashing, rate limiting, and CORS restrictions.  
* **Frontend Hosting**: Static and Next.js/Tailwind pages hosted on Vercel.  
* **Third-Party Integrations**: Apache Commons CSV for attendance/certificate imports, Cloudinary/S3 for event image object storage, Formspree for contact forms.

### **Database Schema Architecture**

* `members`: Stores student demographic records created automatically from attendance CSV imports (`id`, `full_name`, `email` unique).  
* `events`: Manages event listings (`id`, `title`, `type`, `date`, `time`, `location`, `description`, `capacity`).  
* `attendance`: Relational join table mapping student participation to specific events (`id`, `member_id`, `event_id`).  
* `certificates`: Light verification records synced from the desktop app (`id`, `code` unique, `member_id`, `event_id`, `issued_at`).  
* `event_photos`: Past event photo gallery mapping (`id`, `event_id`, `image_url`, `caption`, `is_cover`).  
* `team_members`: Dynamic team roster managed via dashboard (`id`, `full_name`, `role_title`, `study_area`, `photo_url`, `linkedin_url`, `github_url`, `display_order`, `is_visible`).  
* `settings`: Stores configurable points per event type (Hackathon: 100, Workshop: 50, Tech Talk: 30, Study Jam: 20).  
* `admins`: Protected credentials table (`id`, `email`, `password_hash`).

### **Core Platform Features**

* **Public API**: Exposes non-sensitive endpoints including `/api/events` (upcoming events), `/api/past-events` (filtered to past events containing photos), `/api/leaderboard` (with name search and event-type filter), `/api/team`, and `/api/verify/{code}`.  
* **QR Code Check-In System**: Dynamically generates unique QR codes for events; members scan to register check-in, which automatically validates attendance and sends email confirmations.  
* **Certificate Verification Engine**: The public `/api/verify/{code}` endpoint verifies issued codes against the database, returning holder name, event title, event type, and issue date without exposing personal email addresses.  
* **Admin Dashboard**: Protected web portal enforcing JWT access for full CRUD management over events, team rosters, photo uploads, attendance CSV processing, and certificate record ingestion.

## **2.2 VIK AI Chatbot (RAG-Based BME VIK Assistant)**

An AI-powered academic assistant engineered specifically for BME VIK (Faculty of Electrical Engineering and Informatics) students to resolve inquiries regarding regulations, course schedules, and syllabi without LLM hallucination.

### **Architecture Diagram & Component Flow**

```
[User Query] ──> [FastAPI Endpoint] ──> [Sentence Transformers]
                                              │
                                              ▼
[Grounded Answer] <── [Gemini / GPT-4] <── [Cohere Reranker] <── [FAISS / Chroma Vector DB]
                                              ▲
                                              │
[BME VIK Web Scraper & Ingestion] ────────────┴─ [Document Chunks]
```

### **Tech Stack Breakdown**

* **Execution Framework**: Python with FastAPI REST API endpoints.  
* **Embeddings & Vector Database**: Sentence Transformers generating vector embeddings, indexed using FAISS or Chroma DB.  
* **Reranking & Inference**: Cohere Reranker for context optimization, calling Gemini / OpenAI API / open-source models.  
* **Data Ingestion**: Custom scraping pipelines for BME VIK university portals, rules, and course documentation.

### **Pipeline Capabilities**

* **Scraping & Ingestion**: Automated pipelines extract fragmented information across multiple BME websites, converting HTML/PDF documentation into tokenized chunks.  
* **Multi-Stage Retrieval**: Contextual retrieval matches user queries against the vector database, applying Cohere reranking to optimize context window precision before sending prompts to the LLM.  
* **Grounded Generation**: System prompts strictly constrain answers to retrieved source passages, preventing outdated or fabricated academic guidance.

## **2.3 GDSCommander Discord Bot**

GDSCommander is a containerized automation bot operating on the club's Discord server, serving as an operational bridge between chat members and internal management tools.

### **Tech Stack Breakdown**

* **Core Runtime**: Python 3 utilizing `discord.py` and `uv` package manager.  
* **Infrastructure**: Docker containerization deployed on cloud hosting (Oracle Cloud / DigitalOcean).  
* **State Storage & API Integration**: SQLite for mapping Discord user IDs to Superthread user profiles, integrated via Superthread REST API.  
* **Workflow Automation**: Integrated n8n automated workflow pipelines.

### **Command Suite & Features**

* **Superthread Integration Bridge**: Modals and slash commands (`/st_setup`, `/st_create`) allow members to create, assign, and track task cards on Superthread boards directly from Discord.  
* **Automated Role Assignment**: Interaction listeners map member choices (by academic major, technical interest, or team division) to server roles without manual admin intervention.  
* **Lifecycle & Onboarding Management**: Automated welcome flows, private leave logging, nickname synchronization, and info commands (`/help`, `/join`, `/website`, `/about`, `/techtrivia`, `/linkedin`).  
* **n8n Deadline Sentinel**: Daily background workflows query Superthread for approaching task deadlines, triggering target Discord mentions for assigned members and team leads.

## **2.4 Certificate Generator**

A Python desktop application built to replace manual certificate editing with automated batch generation, typography scaling, dynamic filter rules, and Gmail API dispatching.

### **Tech Stack Breakdown**

* **Core Application**: Python desktop interface (Tkinter / Custom GUI).  
* **Image Processing & Data Handling**: Pillow (PIL) for image canvas text manipulation, Pandas for CSV data processing.  
* **Authentication & Cloud API**: `google-auth`, Gmail API (OAuth2 authorization flow), Google Drive API.

### **Key Capabilities & Solved Challenges**

* **Batch Processing Engine**: Generates certificates in seconds from input CSVs, supporting single-certificate generation, dynamic filters (checked-in members vs. all registrants), and output previews.  
* **Typography & Dynamic Layout**: Dynamic font scaling and two-line text wrapping prevent long name overflow; full Unicode support guarantees accurate rendering of complex scripts, including Arabic.  
* **Distribution & OAuth Safeguards**: Dispatches personalized HTML emails with attachment handling via Gmail API OAuth2 authentication, including send confirmation dialogs, draft persistence, and resend protection.  
* **Dual Format & Drive Export**: Exports output as PDF, JPG, or both simultaneously, automatically organizing generated assets into designated Google Drive event folders.  
* **Automated Verification Sync**: Generates lightweight CSV audit logs (`code`, `email`, `issued_at`) for direct ingestion into the BME Website verification database.  
* **Testing Rigor**: Features a test suite of over 100 automated unit tests validating rendering accuracy, file handling, and email delivery modes.

# **3\. Detailed Specifications of Proposed Projects**

## **3.1 CV ATS Checker**

The CV ATS Checker is planned as an integrated feature within the GDG BME website to help students evaluate resume compatibility against job postings.

### **Tech Stack Breakdown**

* **Frontend**: Next.js with Tailwind CSS styling.  
* **Backend Platform**: Java 21 / Spring Boot 3 REST API orchestration communicating with a Python text parsing microservice.  
* **Document Parsing**: PyMuPDF (`fitz`) and `python-docx` for extracting raw layout and text data from PDF and DOCX files.

### **Feature Breakdown**

* **Document Parsing**: Extracts structured text, sections, and metadata from user-uploaded PDF or Word documents.  
* **ATS Scoring Engine**: Compares resume text against user-provided job descriptions using keyword density analysis, section header matching, and layout compatibility checks.  
* **Actionable Feedback Generation**: Provides a composite percentage score alongside missing technical keywords, structural formatting warnings, and targeted content recommendations.

## **3.2 myBME Student Portal**

An all-in-one student dashboard intended to centralize university life, course tracking, and faculty announcements.

### **Tech Stack Breakdown**

* **Backend Framework**: Django (Python) providing a RESTful backend with OpenAPI / Swagger documentation.  
* **Frontend Application**: React configured with Tailwind CSS.  
* **Database & Ops**: PostgreSQL running within a Docker Compose container setup.

### **Feature Breakdown**

* **Academic Hub**: Centralized campus guides, course directories, and faculty information.  
* **Neptun Announcement Classifier**: Automatically categorizes and extracts critical dates from university administrative messages.  
* **Personalized Academic Schedule**: Syncs class timetables, syllabus requirements, and assignment deadlines into an interactive calendar view.

## **3.3 Flarelytics**

Flarelytics is a proposed lightweight analytics engine built to monitor engagement across GDG on Campus BME web tools and event platforms without sacrificing user privacy.

### **Tech Stack Breakdown**

* **Telemetry Script**: Lightweight, privacy-focused JavaScript client snippet.  
* **Backend API**: REST service for aggregating event interactions and attendance metrics.  
* **Dashboard Visuals**: HTML5 Canvas / Charting tools for visualizing real-time community activity.

### **Feature Breakdown**

* **Real-time Event Tracking**: Measures check-ins, interaction frequency, and project views across club platforms.  
* **Privacy-First Data Collection**: Aggregates anonymous metrics without tracking personal identifiers or storing cookies.

# **4\. Project Management Guidelines & Open-Sourcing Procedures**

## **4.1 Proposal & Evaluation Workflow**

Members proposing technical projects must complete the official GDGoC Project Proposal Form.

```
[Proposal Submission] ──> [Tech Lead Review] ──> [Architecture Evaluation] ──> [Core Team Approval]
```

### **Standard Proposal Form Fields**

* **Project Concept & Objective**: Concise explanation of problem statement and proposed solution.  
* **Club Significance**: Alignment with club goals, technical skill growth, and student community value.  
* **Proposed Tech Stack**: Justification of chosen tools, languages, and frameworks.  
* **Resource & Infrastructure Requirements**: Hosting needs, API keys, database storage, or external dependencies.

## **4.2 GitHub Organization Standards (`gdg-oc-bme`)**

All software assets managed by GDG on Campus BME reside under the official GitHub organization.

* **Repository Management**: Primary branch named `main`; direct commits prohibited.  
* **Branch Protection Rules**: Mandates at least one peer code review approval before merging pull requests.  
* **Dependency Management**: Python projects must use isolated virtual environments (`venv`) or `uv` with pinned requirements files (`requirements.txt` / `pyproject.toml`).  
* **Continuous Integration**: GitHub Actions automated workflow scripts run testing suites on pull requests before merge eligibility.

## **4.3 Open-Sourcing & Community Contribution Lifecycle**

To facilitate student learning and public contributions, internal tools are structured for public open-source releases.

* **Licensing**: Projects are distributed under standard open licenses (such as Creative Commons or MIT).  
* **Documentation Standards**: Public repositories must include comprehensive `README.md` files, environment setup instructions, and issue templates.  
* **Contributor Onboarding**: Non-core community members can contribute by picking up tagged issues ("Good First Issue"), submitting pull requests, and gaining recognition on project credits.

