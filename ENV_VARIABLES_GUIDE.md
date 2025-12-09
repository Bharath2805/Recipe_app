# 🔐 Environment Variables Guide for Streamlit Cloud

This guide shows you exactly how to add your API keys to Streamlit Cloud.

---

## Required Environment Variables

Your app needs these environment variables:

1. **`OPENAI_API_KEY`** - Required for AI recipe generation
2. **`SERPER_API_KEY`** - Optional, for web search functionality

---

## How to Add Environment Variables in Streamlit Cloud

### Method 1: Using the Web Interface (Recommended)

1. **Go to your app on Streamlit Cloud**
   - Visit: https://streamlit.io/cloud
   - Sign in with GitHub
   - Click on your app

2. **Open Settings**
   - Click the **"⚙️ Settings"** button (usually in the top right or sidebar)
   - Or click **"Manage app"** → **"Settings"**

3. **Find "Secrets" Section**
   - Look for **"Secrets"** or **"Environment variables"** tab
   - Click on it

4. **Add Secrets**
   - You'll see a text editor or form
   - Streamlit Cloud uses a special format called `secrets.toml`

### Format for Streamlit Cloud Secrets

Streamlit Cloud uses a `.toml` format. In the secrets editor, enter:

```toml
OPENAI_API_KEY = "sk-your-actual-openai-key-here"
SERPER_API_KEY = "your-serper-api-key-here"
```

**Important:**
- Use double quotes around the values
- No spaces around the `=` sign
- Each key on a new line

### Example:
```toml
OPENAI_API_KEY = "sk-proj-abc123xyz789..."
SERPER_API_KEY = "a1b2c3d4e5f6..."
```

---

## Method 2: Using Streamlit Cloud CLI (Advanced)

If you have Streamlit Cloud CLI installed:

```bash
streamlit secrets write
```

Then paste your secrets in the format above.

---

## Where to Get Your API Keys

### OpenAI API Key:
1. Go to: https://platform.openai.com/api-keys
2. Sign in or create account
3. Click **"Create new secret key"**
4. Copy the key (starts with `sk-`)
5. ⚠️ **Save it immediately** - you won't see it again!

### Serper API Key (Optional):
1. Go to: https://serper.dev
2. Sign up for free account
3. Get your API key from dashboard
4. Copy the key

---

## Verifying Your Secrets Are Set

After adding secrets:

1. **Redeploy your app** (or wait for auto-deploy)
2. **Check the logs** for any "API key not found" errors
3. **Test the app** - try generating a recipe

If you see errors like:
```
KeyError: 'OPENAI_API_KEY'
```

It means the secret wasn't set correctly. Double-check:
- ✅ Secret name is exactly `OPENAI_API_KEY` (case-sensitive)
- ✅ Value is in quotes
- ✅ No extra spaces
- ✅ App was redeployed after adding secrets

---

## Security Best Practices

✅ **DO:**
- Keep your API keys secret
- Use Streamlit Cloud's secrets feature (encrypted)
- Rotate keys if compromised
- Monitor API usage

❌ **DON'T:**
- Commit `.env` file to GitHub
- Share API keys publicly
- Hardcode keys in your code
- Use production keys in development

---

## Troubleshooting

### Issue: "Environment variable not found"
**Solution:** 
- Check secret name matches exactly (case-sensitive)
- Ensure you saved the secrets
- Redeploy the app

### Issue: "Invalid API key"
**Solution:**
- Verify the key is correct (no extra spaces)
- Check if key has expired
- Generate a new key if needed

### Issue: Secrets not showing in app
**Solution:**
- Make sure you're using `os.getenv()` or `st.secrets` in your code
- Check Streamlit Cloud logs
- Verify secrets are saved in the correct app

---

## Quick Checklist

Before deploying:
- [ ] Have OpenAI API key ready
- [ ] Have Serper API key ready (optional)
- [ ] Know how to access Streamlit Cloud settings
- [ ] Understand the secrets format

After deploying:
- [ ] Secrets are added in Streamlit Cloud
- [ ] App redeployed successfully
- [ ] Test recipe generation works
- [ ] No API key errors in logs

---

## Need Help?

- Streamlit Cloud Docs: https://docs.streamlit.io/streamlit-community-cloud
- Secrets Documentation: https://docs.streamlit.io/streamlit-community-cloud/deploy-your-app/secrets-management

---

**Remember:** Your secrets are encrypted and secure in Streamlit Cloud! 🔒

