# 🚀 Deployment Guide for NutriWell Kitchen

This guide covers multiple deployment options for your Streamlit app.

---

## 📋 Pre-Deployment Checklist

Before deploying, ensure:

- [ ] All dependencies are in `requirements.txt`
- [ ] `.env` file is NOT committed (it's in `.gitignore`)
- [ ] API keys are set as environment variables in your deployment platform
- [ ] All data files (`airecipedata/`, `knowledge/`) are included
- [ ] Python version is 3.10-3.12 (avoid 3.13)

---

## 🌐 Option 1: Streamlit Community Cloud (Recommended - Easiest)

**Best for:** Quick deployment, free hosting, zero configuration

### Steps:

1. **Push your code to GitHub**
   ```bash
   git init
   git add .
   git commit -m "Initial commit"
   git remote add origin https://github.com/yourusername/recipe-app.git
   git push -u origin main
   ```

2. **Go to [Streamlit Community Cloud](https://streamlit.io/cloud)**
   - Sign in with GitHub
   - Click "New app"
   - Select your repository
   - Set:
     - **Main file path:** `app.py`
     - **Python version:** 3.12
     - **Branch:** `main` (or your default branch)

3. **Add Environment Variables**
   - Go to "Settings" → "Secrets"
   - Add:
     ```
     OPENAI_API_KEY=your_key_here
     SERPER_API_KEY=your_key_here
     ```

4. **Deploy!**
   - Click "Deploy"
   - Your app will be live at `https://your-app-name.streamlit.app`

### Pros:
- ✅ Free
- ✅ Automatic HTTPS
- ✅ Easy updates (just push to GitHub)
- ✅ No server management

### Cons:
- ❌ Limited to Streamlit apps
- ❌ No custom domain (free tier)

---

## 🐳 Option 2: Docker Deployment (Any Cloud Provider)

**Best for:** Full control, custom infrastructure, scalability

### Create Dockerfile:

```dockerfile
FROM python:3.12-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Expose Streamlit port
EXPOSE 8501

# Health check
HEALTHCHECK CMD curl --fail http://localhost:8501/_stcore/health

# Run Streamlit
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
```

### Deploy to:

#### **Railway** (Easiest Docker option)
1. Go to [railway.app](https://railway.app)
2. New Project → Deploy from GitHub
3. Add environment variables in Railway dashboard
4. Deploy!

#### **Render**
1. Go to [render.com](https://render.com)
2. New → Web Service
3. Connect GitHub repo
4. Set:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `streamlit run app.py --server.port=$PORT --server.address=0.0.0.0`
5. Add environment variables
6. Deploy!

#### **AWS/Azure/GCP**
- Use ECS, App Service, or Cloud Run respectively
- Follow their Docker deployment guides

---

## 🚂 Option 3: Railway (No Docker)

**Best for:** Simple deployment without Docker knowledge

### Steps:

1. **Create `Procfile`** (already created for you)
   ```
   web: streamlit run app.py --server.port=$PORT --server.address=0.0.0.0
   ```

2. **Go to [railway.app](https://railway.app)**
   - New Project → Deploy from GitHub
   - Select your repository
   - Railway auto-detects Python

3. **Set Environment Variables**
   - Go to Variables tab
   - Add `OPENAI_API_KEY` and `SERPER_API_KEY`

4. **Deploy!**
   - Railway automatically builds and deploys

---

## ☁️ Option 4: Heroku

**Best for:** Traditional PaaS, well-documented

### Steps:

1. **Install Heroku CLI**
   ```bash
   # Mac
   brew tap heroku/brew && brew install heroku
   
   # Or download from https://devcenter.heroku.com/articles/heroku-cli
   ```

2. **Login**
   ```bash
   heroku login
   ```

3. **Create Heroku App**
   ```bash
   heroku create your-app-name
   ```

4. **Set Environment Variables**
   ```bash
   heroku config:set OPENAI_API_KEY=your_key_here
   heroku config:set SERPER_API_KEY=your_key_here
   ```

5. **Deploy**
   ```bash
   git push heroku main
   ```

6. **Open App**
   ```bash
   heroku open
   ```

---

## 🔧 Configuration Files

### `Procfile` (for Railway/Heroku)
```
web: streamlit run app.py --server.port=$PORT --server.address=0.0.0.0
```

### `.streamlit/config.toml` (Optional - for Streamlit settings)
```toml
[server]
port = 8501
address = "0.0.0.0"
enableCORS = false
enableXsrfProtection = true

[browser]
gatherUsageStats = false
```

### `runtime.txt` (for Heroku - specify Python version)
```
python-3.12.0
```

---

## 🔐 Environment Variables

Make sure these are set in your deployment platform:

- `OPENAI_API_KEY` - Your OpenAI API key
- `SERPER_API_KEY` - Your Serper API key (optional, for search)

---

## 📦 File Size Considerations

Your app includes large data files:
- `airecipedata/Ingredients/*.json` - Large ingredient databases
- `knowledge/recipes/generated_recipes.json` - Generated recipes

**Options:**
1. **Keep in repo** (easiest, but slower git operations)
2. **Use cloud storage** (S3, GCS) and load at runtime
3. **Use database** (PostgreSQL, MongoDB) for recipes

---

## 🐛 Troubleshooting

### Issue: App crashes on startup
- Check logs in deployment platform
- Verify all environment variables are set
- Ensure Python version is 3.10-3.12

### Issue: Import errors
- Verify `requirements.txt` includes all dependencies
- Check that `src/recipe_appp/` structure is correct

### Issue: API key errors
- Verify environment variables are set correctly
- Check variable names match exactly (case-sensitive)

### Issue: Large file uploads fail
- Consider using cloud storage for data files
- Use `.git-lfs` for large files in Git

---

## 🚀 Quick Deploy Commands

### Streamlit Community Cloud
```bash
git push origin main  # That's it!
```

### Railway
```bash
railway login
railway init
railway up
```

### Heroku
```bash
heroku create your-app-name
heroku config:set OPENAI_API_KEY=xxx SERPER_API_KEY=xxx
git push heroku main
```

---

## 📊 Monitoring & Logs

- **Streamlit Cloud:** View logs in dashboard
- **Railway:** `railway logs`
- **Heroku:** `heroku logs --tail`
- **Docker:** `docker logs <container-id>`

---

## 🔄 Updating Your App

1. Make changes locally
2. Test: `streamlit run app.py`
3. Commit: `git add . && git commit -m "Update"`
4. Push: `git push origin main`
5. Platform auto-deploys (or trigger manual deploy)

---

## 💰 Cost Estimates

| Platform | Free Tier | Paid Tier |
|----------|-----------|-----------|
| Streamlit Cloud | ✅ Free | N/A |
| Railway | ✅ $5/month credit | $5-20/month |
| Render | ✅ Free (limited) | $7-25/month |
| Heroku | ❌ No free tier | $7-25/month |
| AWS/Azure/GCP | ✅ Free tier | Pay-as-you-go |

---

## 🎯 Recommended Approach

**For beginners:** Streamlit Community Cloud  
**For production:** Railway or Render  
**For enterprise:** AWS/Azure/GCP with Docker

---

Need help? Check the platform-specific documentation or open an issue!

