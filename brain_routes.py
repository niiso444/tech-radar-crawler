"网络图"
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "second-brain"))
from network import build_network_data
from flask import Blueprint, jsonify, render_template, request

brain_bp = Blueprint('brain', __name__)


@brain_bp.route("/brain")
def brain_page():
    return render_template("brain.html")


@brain_bp.route("/brain/data")
def brain_data():
    source = request.args.get("source", "github")
    data = build_network_data(source=source)
    return jsonify(data)
