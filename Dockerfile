# Web GUI image for Render (the live site) or any Docker host.
# Runs PostgreSQL and the FastAPI app in one container on port 7860.
# Card images are the public-domain 1909 Rider-Waite-Smith art (static/cards). The Thoth
# paintings are copyrighted and never go in the image.
# Pinned to an exact Python release and image digest so every build uses the same base;
# Dependabot (docker in .github/dependabot.yml) opens a PR when a newer 3.12 patch or digest is out.
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Runs as a non-root user (uid 1000).
RUN useradd -m -u 1000 user
ENV HOME=/home/user \
    PATH=/usr/lib/postgresql/17/bin:/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PGDATA=/home/user/pgdata
WORKDIR /home/user/app

COPY --chown=user pyproject.toml README.md requirements-lock.txt ./
COPY --chown=user src ./src
RUN pip install --no-cache-dir -c requirements-lock.txt -e .

COPY --chown=user templates ./templates
COPY --chown=user static/js ./static/js
COPY --chown=user static/cards ./static/cards
COPY --chown=user static/site ./static/site
COPY --chown=user static/fonts ./static/fonts
COPY --chown=user database/schema.sql ./database/schema.sql
COPY --chown=user deploy/start.sh ./start.sh

USER user
EXPOSE 7860
CMD ["./start.sh"]
