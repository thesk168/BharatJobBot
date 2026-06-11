# Use a lightweight python image
FROM python:3.11-slim

# Install system dependencies needed for playwright and general tools
RUN apt-get update && apt-get install -y \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# Set up working directory and install python requirements
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Install Playwright dependencies (requires root privileges)
RUN playwright install-deps chromium

# Create a non-root user (UID 1000) for Hugging Face Spaces
RUN useradd -m -u 1000 user

# Pre-create the directory and ensure it belongs to the non-root user
RUN mkdir -p /home/user/app && chown -R user:user /home/user/app
WORKDIR /home/user/app

# Copy application files and ensure they are owned by the non-root user
COPY --chown=user:user . .

# Set env paths for the non-root user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PLAYWRIGHT_BROWSERS_PATH=/home/user/.cache/ms-playwright

# Switch to the non-root user
USER user

# Install the Chromium browser binary (stored in the non-root user's home directory)
RUN playwright install chromium

# Expose port 7860 (Hugging Face default)
EXPOSE 7860
ENV PORT=7860

# Run the application
CMD ["python", "main.py"]
