# The live container contains only the runtime and the explicitly selected
# public website assets. No source repository or private map cache is served.
FROM node:24.22.3-bookworm-slim AS node
FROM python:3.12-slim-bookworm AS runtime-base
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm && \
    apt-get update && apt-get install -y --no-install-recommends libstdc++6 && \
    rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY web/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && \
    pip install --no-cache-dir --no-deps --target /opt/spatial duckdb-core-ext-spatial==2.0.0 && \
    pip install --no-cache-dir --no-deps --target /opt/httpfs duckdb-core-ext-httpfs==2.0.1
COPY runtime_tinyworlds/original/package.json runtime_tinyworlds/original/package-lock.json ./runtime_tinyworlds/original/
RUN cd runtime_tinyworlds/original && npm ci --omit=dev && npm cache clean --force

FROM runtime-base AS web-build
RUN apt-get update && apt-get install -y --no-install-recommends curl unzip libfontconfig1 && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL --retry 2 -o /tmp/godot.zip https://github.com/godotengine/godot-builds/releases/download/4.7.2-stable/Godot_v4.7.2-stable_linux.x86_64.zip && \
    unzip -q /tmp/godot.zip -d /opt/godot && \
    echo '8d106cbe6144c2dc7e881d61d2429c1a8a76e6b22ef48bd5e48dcf934953f71e  /opt/godot/Godot_v4.7.2-stable_linux.x86_64' | sha256sum -c - && \
    ln -s /opt/godot/Godot_v4.7.2-stable_linux.x86_64 /usr/local/bin/godot && \
    rm /tmp/godot.zip
RUN curl -fsSL --retry 2 -o /tmp/templates.tpz https://github.com/godotengine/godot-builds/releases/download/4.7.2-stable/Godot_v4.7.2-stable_export_templates.tpz && \
    echo 'ca4d71c4d7b81dfc15d1a98baa07534aa95b03fdda78a0075b06672e1648d2e5f40980c9adc28d23e1b92e732ee7bf3461997aa804af74ec2fcd7a93ccb84079  /tmp/templates.tpz' | sha512sum -c - && \
    mkdir -p /root/.local/share/godot/export_templates/4.7.2.stable && \
    unzip -j -q /tmp/templates.tpz templates/version.txt templates/web_nothreads_release.zip templates/web_nothreads_debug.zip -d /root/.local/share/godot/export_templates/4.7.2.stable && \
    rm /tmp/templates.tpz
COPY project.godot export_presets.cfg README.md config.json ./
COPY scripts ./scripts
COPY scenes ./scenes
COPY assets ./assets
COPY baker ./baker
COPY runtime_tinyworlds ./runtime_tinyworlds
COPY tools ./tools
COPY archive/legacy-player/scripts/loader.gd archive/legacy-player/scripts/world.gd ./archive/legacy-player/scripts/
COPY archive/legacy-player/saved_logs/log_p13.json ./archive/legacy-player/saved_logs/
COPY web/prepare_font.py ./web/prepare_font.py
COPY web/server.py ./web/server.py
COPY web/tests ./web/tests
RUN mkdir -p runtime_tinyworlds/original/extensions duckdb && \
    cp /opt/spatial/.duckdb_extensions/v2.0.0/linux_amd64/spatial.duckdb_extension runtime_tinyworlds/original/extensions/ && \
    cp /opt/httpfs/.duckdb_extensions/v2.0.1/linux_amd64/httpfs.duckdb_extension duckdb/ && \
    pip install --no-cache-dir pytest==9.2.0 httpx==0.28.1 && \
    python -m pytest -q baker/tests/ web/tests/ && \
    node --test runtime_tinyworlds/original/original_smoke.test.mjs
RUN python web/prepare_font.py && mkdir -p /out/play && \
    /opt/godot/Godot_v4.7.2-stable_linux.x86_64 --headless --path . --editor --import --quit && \
    XDG_DATA_HOME="$(mktemp -d)" /opt/godot/Godot_v4.7.2-stable_linux.x86_64 --headless --path . --script res://tools/tests/test_web_worker.gd && \
    /opt/godot/Godot_v4.7.2-stable_linux.x86_64 --headless --path . --export-release 'Web Trial' /out/play/index.html
COPY web/public /out
COPY docs/media/forbidden-city.png /out/forbidden-city.png
RUN cp assets/fonts/OFL.txt /out/font-license.txt

FROM runtime-base AS final
ENV PYTHONUNBUFFERED=1
COPY baker ./baker
COPY runtime_tinyworlds ./runtime_tinyworlds
COPY tools/tinyworlds_regions ./tools/tinyworlds_regions
COPY config.json ./config.json
COPY web/server.py ./web/server.py
COPY --from=web-build /out ./web/dist
RUN mkdir -p duckdb runtime_tinyworlds/original/extensions && \
    cp /opt/httpfs/.duckdb_extensions/v2.0.1/linux_amd64/httpfs.duckdb_extension duckdb/ && \
    cp /opt/spatial/.duckdb_extensions/v2.0.0/linux_amd64/spatial.duckdb_extension runtime_tinyworlds/original/extensions/ && \
    useradd --create-home --uid 10001 lifelog
USER lifelog
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn web.server:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
