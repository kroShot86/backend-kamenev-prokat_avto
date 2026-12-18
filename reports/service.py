from flask import Flask, request, jsonify

app = Flask(__name__)


@app.get('/health')
def health():
    return jsonify({"status": "ok"})


@app.post('/report')
def report():
    data = request.get_json(silent=True) or {}
    print(f"[reports] got event: {str(data).encode('ascii', 'ignore').decode()}", flush=True)
    return jsonify({"received": True, "data": data}), 200


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)