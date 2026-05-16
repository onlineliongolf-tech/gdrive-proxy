import os
import json
from flask import Flask, request, jsonify, Response
from google.oauth2 import service_account
from googleapiclient.discovery import build
import requests

app = Flask(__name__)

SCOPES = ['https://www.googleapis.com/auth/drive']

def get_drive_service():
    sa_json = os.environ.get('SERVICE_ACCOUNT_JSON')
    if not sa_json:
        raise ValueError("SERVICE_ACCOUNT_JSON not set")
    sa_info = json.loads(sa_json)
    creds = service_account.Credentials.from_service_account_info(sa_info, scopes=SCOPES)
    return build('drive', 'v3', credentials=creds)

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok', 'proxy': 'gdrive-proxy-render'})

@app.route('/list', methods=['GET'])
def list_files():
    try:
        service = get_drive_service()
        folder_id = request.args.get('folder')
        q = f"'{folder_id}' in parents" if folder_id else None
        results = service.files().list(
            q=q, pageSize=100,
            fields='files(id, name, mimeType, modifiedTime, size, parents)'
        ).execute()
        return jsonify(results)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/download', methods=['GET'])
def download_file():
    try:
        file_id = request.args.get('fileId')
        if not file_id:
            return jsonify({'error': 'Missing fileId'}), 400
        service = get_drive_service()
        meta = service.files().get(fileId=file_id, fields='name,mimeType').execute()
        creds = service._http.credentials
        creds.refresh(requests.Request())
        headers = {'Authorization': f'Bearer {creds.token}'}
        url = f'https://www.googleapis.com/drive/v3/files/{file_id}?alt=media'
        resp = requests.get(url, headers=headers, stream=True)
        return Response(
            resp.iter_content(chunk_size=8192),
            headers={
                'Content-Type': meta.get('mimeType', 'application/octet-stream'),
                'Content-Disposition': f"attachment; filename={meta.get('name', 'download')}"
            }
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/upload', methods=['POST'])
def upload_file():
    try:
        service = get_drive_service()
        folder_id = request.args.get('folder')
        file_name = request.headers.get('X-File-Name', 'uploaded_file')
        mime_type = request.headers.get('Content-Type', 'application/octet-stream')
        from googleapiclient.http import MediaIoBaseUpload
        import io
        metadata = {'name': file_name}
        if folder_id:
            metadata['parents'] = [folder_id]
        media = MediaIoBaseUpload(io.BytesIO(request.data), mimetype=mime_type, resumable=True)
        file = service.files().create(body=metadata, media_body=media,
            fields='id, name, mimeType, webViewLink').execute()
        return jsonify(file)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/search', methods=['GET'])
def search_files():
    try:
        service = get_drive_service()
        query = request.args.get('q')
        if not query:
            return jsonify({'error': 'Missing q parameter'}), 400
        results = service.files().list(
            q=f"name contains '{query}'",
            pageSize=50,
            fields='files(id, name, mimeType, modifiedTime, size)'
        ).execute()
        return jsonify(results)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port)
