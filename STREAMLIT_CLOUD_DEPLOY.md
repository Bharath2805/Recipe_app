# 🚀 Streamlit Cloud Deployment Guide

Quick guide to deploy your Recipe App to Streamlit Community Cloud.

---

## Step 1: Push Code to GitHub

### Initialize Git (if not done):
```bash
cd /Users/bharathkumarreddygorla/Desktop/recipe_appp
git init
git remote add origin https://github.com/Bharath2805/Recipe_app.git
```

### Add and Commit Files:
```bash
# Add all files
git add .

# Commit
git commit -m "Initial commit - Recipe App with Streamlit"

# Push to GitHub
git branch -M main
git push -u origin main
```

**Note:** If you get authentication errors, you may need to:
- Use a Personal Access Token instead of password
- Or use SSH: `git remote set-url origin git@github.com:Bharath2805/Recipe_app.git`

---

## Step 2: Deploy on Streamlit Cloud

### 2.1 Go to Streamlit Cloud
1. Visit: **https://streamlit.io/cloud**
2. Click **"Sign in"** (top right)
3. Sign in with your **GitHub account**

### 2.2 Create New App
1. Click **"New app"** button
2. You'll see a form to configure your app

### 2.3 Configure App Settings

Fill in the form:

- **Repository:** Select `Bharath2805/Recipe_app` from dropdown
- **Branch:** `main` (or your default branch)
- **Main file path:** `app.py` ⚠️ **Important: This must be `app.py`**
- **Python version:** `3.12` (recommended)

### 2.4 Add Environment Variables (API Keys)

**This is the most important step!**

1. Click **"Advanced settings"** (or look for "Secrets" section)
2. You'll see a section for **"Secrets"** or **"Environment variables"**
3. Click **"New secret"** or **"Add secret"**

Add these secrets one by one:

#### Secret 1: OpenAI API Key
- **Key name:** `OPENAI_API_KEY`
- **Value:** Your OpenAI API key (starts with `sk-...`)

#### Secret 2: Serper API Key (Optional but recommended)
- **Key name:** `SERPER_API_KEY`
- **Value:** Your Serper API key

**Example format in Streamlit Cloud:**
```
OPENAI_API_KEY=sk-your-actual-key-here
SERPER_API_KEY=your-serper-key-here
```

**OR** if Streamlit Cloud uses a different format (key-value pairs):
- Just enter the key name and value separately in the form

### 2.5 Deploy!

1. Click **"Deploy"** button
2. Wait 2-5 minutes for the build to complete
3. You'll see build logs in real-time
4. Once successful, you'll get a URL like:
   ```
   https://recipe-app-bharath2805.streamlit.app
   ```

---

## Step 3: Verify Deployment

1. **Check the logs** for any errors
2. **Open your app URL** in a browser
3. **Test the app:**
   - Try generating a recipe
   - Check if API calls work
   - Verify environment variables are loaded

---

## 🔧 Troubleshooting

### Issue: "Module not found" errors
**Solution:** Make sure `requirements.txt` includes all dependencies

### Issue: "API key not found" errors
**Solution:** 
- Double-check secret names: `OPENAI_API_KEY` and `SERPER_API_KEY`
- Make sure they're spelled exactly (case-sensitive)
- Re-deploy after adding secrets

### Issue: Build fails
**Solution:**
- Check build logs for specific errors
- Verify Python version is 3.10-3.12
- Ensure `app.py` is in the root directory

### Issue: App loads but API calls fail
**Solution:**
- Verify environment variables are set correctly
- Check API keys are valid
- Look at Streamlit Cloud logs for error messages

---

## 📝 Quick Reference

**Your GitHub Repo:** https://github.com/Bharath2805/Recipe_app

**Streamlit Cloud:** https://streamlit.io/cloud

**Environment Variables Needed:**
- `OPENAI_API_KEY`
- `SERPER_API_KEY` (optional)

**Main File:** `app.py`

**Python Version:** `3.12`

---

## 🔄 Updating Your App

After making changes:

1. **Commit changes:**
   ```bash
   git add .
   git commit -m "Update: description of changes"
   git push origin main
   ```

2. **Streamlit Cloud auto-deploys!**
   - It watches your GitHub repo
   - Automatically rebuilds on new commits
   - Usually takes 2-3 minutes

---

## 🎉 You're Done!

Once deployed, share your app URL with others!

**Need help?** Check Streamlit Cloud docs: https://docs.streamlit.io/streamlit-community-cloud

