# OCR Engine Comparison

Compare OCR engines (PaddleOCR vs Tesseract) on your documents.

![OCR Comparison Results](result1.png)

## Run Locally

### Backend
```bash
cd backend
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000

## Run with Docker

```bash
docker-compose up
```

Open http://localhost:3000