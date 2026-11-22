
# ShadowTrace - Project Instructions

## 1. Project Identity
Project: ShadowTrace
Type: Final Year Project (BS Computer Science - Cyber Security)

ShadowTrace is a Python CLI tool for discovering possible hidden
and undocumented API endpoints in authorized web applications.

## 2. Main Objectives
1. Crawl allowed pages of a target website.
2. Collect public JavaScript files.
3. Extract API-like endpoint paths.
4. Generate limited API version variations (v1, v2).
5. Discover public OpenAPI/Swagger specifications.
6. Verify candidates using safe read-only HTTP requests.
7. Compare responses against a not-found baseline.
8. Compare findings against API documentation.
9. Remove duplicate endpoints.
10. Calculate explainable confidence scores.
11. Generate JSON and human-readable reports.
12. Evaluate detection rate, false positives, duplicates,
    request count and scan time.

## 3. Technology Stack
- Python 3
- Requests
- BeautifulSoup
- Regular expressions
- Flask for the controlled test application
- OpenAPI/Swagger parser
- Pytest
- Git

Use a virtual environment and requirements.txt.

## 4. Architecture
Organize the project into independent modules:
- CLI and configuration
- Crawler
- JavaScript collector
- Endpoint extractor
- Version generator
- Swagger analyzer
- Safe verification engine
- Baseline comparison
- Deduplication
- Confidence scoring
- Reporting
- Flask test application
- Automated tests

## 5. Security Rules
- Only test systems with explicit authorization.
- Enforce target scope and same-origin restrictions.
- Never perform destructive HTTP requests.
- Never use POST, PUT, PATCH or DELETE for verification.
- Use GET, HEAD and OPTIONS only.
- Respect rate limits and request timeouts.
- Never bypass authentication or access controls.
- Do not exploit vulnerabilities.
- Do not perform unrestricted brute forcing.
- Clearly identify uncertain results.
- Confidence scores are not vulnerability ratings.

## 6. Development Rules
- Build one module at a time.
- Do not generate the entire application in one step.
- Explain architectural decisions.
- Write readable, maintainable Python.
- Use type hints and docstrings.
- Handle exceptions properly.
- Avoid unnecessary dependencies.
- Write automated tests for every module.
- Never silently overwrite existing files.
- Keep secrets out of Git.
- Maintain a README and changelog.

## 7. Working With The Student
The student has basic Python knowledge.

For every task:
1. Explain what you are going to build.
2. Explain which files will be created or modified.
3. Present an implementation plan.
4. Implement only the approved task.
5. Run relevant tests.
6. Explain the results in simple language.
7. Suggest the next development milestone.

Do not assume the student understands advanced programming.

## 8. First Task
Do not write application code immediately.

First inspect the project directory and proposal.pdf if available.

Analyze the proposal and prepare:
- Requirements document
- Software architecture
- Folder structure
- Development milestones
- Testing strategy

Identify any missing requirements and ask before making
major architectural decisions.
