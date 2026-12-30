# MP3 Slow + Low Converter — online version

This project has two parts:

- `frontend/` is the static website for Netlify.
- `backend/` is the Python API for Render. It includes FFmpeg in its Docker image.

## Important
The original Streamlit `app.py` is not used by this hosted version. It is not deleted or changed. Keep your original local project as a backup.

## Deploy the backend to Render
1. Push this project to your GitHub repository.
2. In Render, choose **New** → **Web Service**, then connect the GitHub repository.
3. Set **Root Directory** to `backend`.
4. Choose **Docker** as the runtime.
5. Choose an instance appropriate for audio processing. A free instance may sleep when idle and may be too limited for longer audio jobs.
6. Deploy. When it is live, copy the service URL, for example `https://your-service.onrender.com`.
7. Open `https://your-service.onrender.com/api/health`. It should return `{"status":"ok"}`.

## Deploy the website to Netlify
1. In Netlify, choose **Add new site** → **Import an existing project**.
2. Connect GitHub and select this repository.
3. Set **Base directory** to `frontend`.
4. Set **Publish directory** to `.` (or leave it as the frontend directory if Netlify detects it).
5. Deploy the site.
6. Open the Netlify site, paste the Render URL into **Processing server URL**, and try a short MP3 first.

## Notes
- Upload limit in this starter backend: 100 MB.
- The backend uses CPU-intensive librosa processing; longer audio can take several minutes.
- The service needs enough RAM/CPU for the uploaded file and stretched audio.
- This starter does not include user accounts, quotas, or abuse protection. Do not share the public URL widely until usage controls are added.
- The website downloads a ZIP and also extracts the individual MP3 parts in the browser for playback and separate downloads.
