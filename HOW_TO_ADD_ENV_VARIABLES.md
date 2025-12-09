# 🔐 How to Add Environment Variables in Streamlit Cloud

## Quick Guide - Adding Your API Keys

---

## Step-by-Step Instructions

### 1. After Creating Your App on Streamlit Cloud

Once you've:
- Selected your repository (`Bharath2805/Recipe_app`)
- Set main file to `app.py`
- Set Python version to `3.12`

**Before clicking "Deploy"**, look for the **"Secrets"** section.

---

### 2. Find the Secrets Section

You'll see one of these:
- **"Advanced settings"** button → Click it → Look for **"Secrets"**
- **"Secrets"** tab directly visible
- **"Environment variables"** section

---

### 3. Add Your Secrets

Streamlit Cloud uses a `.toml` format. In the secrets editor, paste this format:

```toml
OPENAI_API_KEY = "paste-your-actual-openai-key-here"
SERPER_API_KEY = "paste-your-actual-serper-key-here"
```

---

### 4. Get Your API Keys

#### OpenAI API Key:
1. Go to: https://platform.openai.com/api-keys
2. Sign in
3. Click **"Create new secret key"**
4. Copy the key (starts with `sk-`)
5. Paste it in the secrets editor (replace the placeholder)

#### Serper API Key (Optional):
1. Go to: https://serper.dev
2. Sign up (free tier available)
3. Get your API key from dashboard
4. Paste it in the secrets editor

---

### 5. Example (What It Should Look Like)

**❌ DON'T use this - it's just an example:**
```toml
OPENAI_API_KEY = "sk-proj-abc123xyz789def456ghi012jkl345mno678pqr901stu234vwx567"
SERPER_API_KEY = "a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6"
```

**✅ DO use your actual keys:**
```toml
OPENAI_API_KEY = "sk-your-real-key-from-openai"
SERPER_API_KEY = "your-real-key-from-serper"
```

---

## Important Format Rules

✅ **DO:**
- Use double quotes `"` around the values
- Keep `=` with spaces: `KEY = "value"`
- Put each key on a new line
- Use exact key names: `OPENAI_API_KEY` (case-sensitive)

❌ **DON'T:**
- Use single quotes
- Add spaces around `=` like `KEY="value"` (Streamlit prefers spaces)
- Forget the quotes
- Use wrong case: `openai_api_key` ❌

---

## Visual Guide

When you're in Streamlit Cloud, you'll see something like this:

```
┌─────────────────────────────────────┐
│  Repository: Bharath2805/Recipe_app│
│  Branch: main                       │
│  Main file: app.py                  │
│  Python: 3.12                       │
│                                     │
│  [Advanced settings ▼]             │
│  ┌───────────────────────────────┐ │
│  │ Secrets:                      │ │
│  │ ┌───────────────────────────┐ │ │
│  │ │ OPENAI_API_KEY = "sk-..." │ │ │
│  │ │ SERPER_API_KEY = "..."    │ │ │
│  │ └───────────────────────────┘ │ │
│  └───────────────────────────────┘ │
│                                     │
│  [Deploy] button                   │
└─────────────────────────────────────┘
```

---

## After Adding Secrets

1. **Click "Deploy"**
2. **Wait 2-5 minutes** for build
3. **Check logs** - should see "Deployed successfully"
4. **Test your app** - try generating a recipe

---

## Verify Secrets Are Working

If your app shows errors like:
```
KeyError: 'OPENAI_API_KEY'
```

**Fix:**
1. Go back to app settings
2. Check secrets are saved
3. Verify format is correct
4. Redeploy

---

## Quick Copy-Paste Template

Copy this and replace with your actual keys:

```toml
OPENAI_API_KEY = "your-key-here"
SERPER_API_KEY = "your-key-here"
```

---

## Need Your Keys?

### From Your Local `.env` File:

If you have a `.env` file locally, you can copy the values from there:

```bash
# View your .env file (don't share this!)
cat .env
```

Then copy the values and paste them into Streamlit Cloud secrets.

**⚠️ Important:** Never commit your `.env` file to GitHub! It's already in `.gitignore`.

---

## Troubleshooting

### "Secret not found" error
- Check secret name is exactly `OPENAI_API_KEY` (case-sensitive)
- Make sure you saved the secrets
- Redeploy after adding secrets

### "Invalid API key" error
- Verify the key is correct (no extra spaces)
- Check if key has expired
- Generate a new key if needed

### Can't find Secrets section
- Look for "Advanced settings" or "Settings" button
- Some interfaces show it as "Environment variables"
- Try clicking around the deployment form

---

## Summary

1. **Go to Streamlit Cloud** → Your app → Settings
2. **Find "Secrets"** section
3. **Paste this format:**
   ```toml
   OPENAI_API_KEY = "your-actual-key"
   SERPER_API_KEY = "your-actual-key"
   ```
4. **Save and Deploy**

That's it! 🎉

