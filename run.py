from waitress import serve

from app import create_app

app = create_app()

if __name__ == "__main__":
    print("Сайт запущен: http://localhost:5000  (Ctrl+C для остановки)")
    serve(app, host="localhost", port=5000)
