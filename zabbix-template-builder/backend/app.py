"""Flask API + static frontend for the Zabbix Template Builder."""

from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any, Dict

from flask import Flask, jsonify, request, send_file, send_from_directory

from .base_templates import get_base_template, get_base_templates
from .examples import get_example, get_examples
from .template import TemplateBuilderError, TemplateRepository, export_xml, export_yaml, validate_template

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
    repo = TemplateRepository()

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True})

    @app.get("/api/examples")
    def list_examples():
        return jsonify({"examples": get_examples()})

    @app.get("/api/base-templates")
    def list_base_templates():
        return jsonify({"templates": get_base_templates()})

    @app.get("/api/base-templates/<template_id>")
    def get_base_template_endpoint(template_id: str):
        template = get_base_template(template_id)
        if not template:
            return jsonify({"error": "Template base não encontrado"}), 404
        return jsonify({"template": template})

    @app.get("/api/examples/<example_id>")
    def get_example_endpoint(example_id: str):
        example = get_example(example_id)
        if not example:
            return jsonify({"error": "Exemplo não encontrado"}), 404
        return jsonify({"example": example})

    @app.get("/api/templates")
    def list_templates():
        return jsonify({"templates": repo.list()})

    @app.post("/api/templates")
    def create_template():
        raw = request.get_json(silent=True) or {}
        try:
            template = repo.create(raw)
        except TemplateBuilderError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"template": template}), 201

    @app.get("/api/templates/<template_id>")
    def get_template(template_id: str):
        template = repo.get(template_id)
        if not template:
            return jsonify({"error": "Template não encontrado"}), 404
        return jsonify({"template": template})

    @app.put("/api/templates/<template_id>")
    def update_template(template_id: str):
        raw = request.get_json(silent=True) or {}
        try:
            template = repo.update(template_id, raw)
        except TemplateBuilderError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"template": template})

    @app.delete("/api/templates/<template_id>")
    def delete_template(template_id: str):
        if not repo.delete(template_id):
            return jsonify({"error": "Template não encontrado"}), 404
        return jsonify({"ok": True})

    @app.post("/api/export")
    def export_current():
        raw = request.get_json(silent=True) or {}
        fmt = (request.args.get("format") or "yaml").lower()
        try:
            template = validate_template(raw)
            if fmt == "yaml":
                content = export_yaml(template)
                mimetype = "application/x-yaml"
            elif fmt == "xml":
                content = export_xml(template)
                mimetype = "application/xml"
            else:
                return jsonify({"error": "Formato inválido. Use yaml ou xml"}), 400
        except TemplateBuilderError as exc:
            return jsonify({"error": str(exc)}), 400
        filename = f"{template['name']}.{fmt}"
        return send_file(io.BytesIO(content.encode("utf-8")), mimetype=mimetype, as_attachment=True, download_name=filename)

    @app.get("/api/templates/<template_id>/export")
    def export_template(template_id: str):
        template = repo.get(template_id)
        if not template:
            return jsonify({"error": "Template não encontrado"}), 404
        fmt = (request.args.get("format") or "yaml").lower()
        try:
            if fmt == "yaml":
                content = export_yaml(template)
                mimetype = "application/x-yaml"
                filename = f"{template['name']}.yaml"
            elif fmt == "xml":
                content = export_xml(template)
                mimetype = "application/xml"
                filename = f"{template['name']}.xml"
            else:
                return jsonify({"error": "Formato inválido. Use yaml ou xml"}), 400
        except TemplateBuilderError as exc:
            return jsonify({"error": str(exc)}), 400
        return send_file(io.BytesIO(content.encode("utf-8")), mimetype=mimetype, as_attachment=True, download_name=filename)

    @app.get("/")
    def index():
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.get("/static/<path:filename>")
    def static_files(filename: str):
        return send_from_directory(FRONTEND_DIR / "static", filename)

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=False)
