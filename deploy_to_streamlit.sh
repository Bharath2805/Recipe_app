#!/bin/bash

# Quick deployment script for Streamlit Cloud
# This script helps you push your code to GitHub

echo "🚀 Preparing to deploy Recipe App to Streamlit Cloud..."
echo ""

# Check if git is initialized
if [ ! -d ".git" ]; then
    echo "❌ Git not initialized. Run: git init"
    exit 1
fi

# Check if remote is set
if ! git remote get-url origin &>/dev/null; then
    echo "📦 Setting up GitHub remote..."
    git remote add origin https://github.com/Bharath2805/Recipe_app.git
fi

echo "📝 Current status:"
git status --short

echo ""
echo "📤 Ready to push to GitHub!"
echo ""
echo "Next steps:"
echo "1. Review the files above"
echo "2. Run: git add ."
echo "3. Run: git commit -m 'Deploy to Streamlit Cloud'"
echo "4. Run: git push -u origin main"
echo ""
echo "Then go to: https://streamlit.io/cloud"
echo ""

