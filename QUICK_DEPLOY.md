# ⚡ Quick Deploy to Streamlit Cloud - Step by Step

Follow these steps to deploy your Recipe App to Streamlit Cloud.

---

## 📋 Step 1: Push Code to GitHub

### 1.1 Add all files to Git
```bash
cd /Users/bharathkumarreddygorla/Desktop/recipe_appp
git add .
```

### 1.2 Commit
```bash
git commit -m "Deploy Recipe App to Streamlit Cloud"
```

### 1.3 Push to GitHub
```bash
git branch -M main
git push -u origin main
```

**Note:** If you get authentication errors:
- Use a GitHub Personal Access Token (not password)
- Or set up SSH keys

---

## 🌐 Step 2: Deploy on Streamlit Cloud

### 2.1 Go to Streamlit Cloud
1. Visit: **https://streamlit.io/cloud**
2. Click **"Sign in"** (top right)
3. Sign in with your **GitHub account** (same account as your repo)

### 2.2 Create New App
1. Click the **"New app"** button
2. You'll see a deployment form

### 2.3 Fill in App Details

**Repository:**
- Select: `Bharath2805/Recipe_app` from the dropdown

**Branch:**
- Select: `main`

**Main file path:**
- Enter: `app.py` ⚠️ **Must be exactly `app.py`**

**Python version:**
- Select: `3.12` (or 3.11 if 3.12 not available)

### 2.4 Add Environment Variables (API Keys)

**This is the MOST IMPORTANT step!**

1. **Before clicking "Deploy"**, look for **"Advanced settings"** or **"Secrets"** section
2. Click to expand it
3. You'll see a text editor for secrets

4. **Add your secrets in this format:**

```toml
OPENAI_API_KEY = "sk-your-actual-openai-key-here"
SERPER_API_KEY = "your-serper-api-key-here"
```

**Important Notes:**
- Replace `sk-your-actual-openai-key-here` with your real OpenAI API key
- Replace `your-serper-api-key-here` with your real Serper API key
- Keep the quotes around the values
- No spaces around the `=` sign

**Example (don't use these, use your real keys):**
```toml
OPENAI_API_KEY = "sk-proj-abc123xyz789..."
SERPER_API_KEY = "a1b2c3d4e5f6..."
```

### 2.5 Deploy!

1. Click the **"Deploy"** button
2. Wait 2-5 minutes
3. Watch the build logs
4. When successful, you'll see: ✅ **"Your app is live!"**

---

## 🔗 Step 3: Get Your App URL

After deployment, Streamlit Cloud will give you a URL like:
```
https://recipe-app-bharath2805.streamlit.app
```

**Share this URL with others!** 🎉

---

## 🔧 Step 4: Verify Everything Works

1. **Open your app URL** in a browser
2. **Test recipe generation:**
   - Select a validation mode
   - Enter some ingredients
   - Try generating a recipe
3. **Check for errors:**
   - If you see "API key not found" → Go back to Step 2.4
   - If app doesn't load → Check build logs

---

## 🐛 Troubleshooting

### Problem: "Module not found"
**Solution:** Make sure `requirements.txt` has all dependencies

### Problem: "API key not found"
**Solution:** 
- Go to app settings → Secrets
- Verify secrets are saved correctly
- Check spelling: `OPENAI_API_KEY` (case-sensitive)
- Redeploy after adding secrets

### Problem: Build fails
**Solution:**
- Check build logs for specific error
- Verify Python version is 3.10-3.12
- Ensure `app.py` is in root directory

### Problem: Can't push to GitHub
**Solution:**
- Use Personal Access Token instead of password
- Or set up SSH keys for GitHub

---

## 📝 Quick Reference

**Your GitHub Repo:** https://github.com/Bharath2805/Recipe_app

**Streamlit Cloud:** https://streamlit.io/cloud

**Required Secrets:**
- `OPENAI_API_KEY` (required)
- `SERPER_API_KEY` (optional but recommended)

**Main File:** `app.py`

**Python Version:** `3.12`

---

## 🔄 Updating Your App Later

After making code changes:

```bash
git add .
git commit -m "Update: description"
git push origin main
```

**Streamlit Cloud auto-deploys!** (takes 2-3 minutes)

---

## ✅ Checklist

Before deploying:
- [ ] Code pushed to GitHub
- [ ] Have OpenAI API key ready
- [ ] Have Serper API key ready
- [ ] Know how to access Streamlit Cloud

After deploying:
- [ ] App deployed successfully
- [ ] Secrets added correctly
- [ ] App URL works
- [ ] Recipe generation works
- [ ] No errors in logs

---

## 🎉 You're Done!

Your app is now live on the internet! Share the URL with friends and family!

**Need help?** Check the detailed guides:
- `ENV_VARIABLES_GUIDE.md` - For detailed secrets setup
- `STREAMLIT_CLOUD_DEPLOY.md` - For more deployment details
- `DEPLOYMENT.md` - For all deployment options

