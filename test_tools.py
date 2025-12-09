# test_tools.py
try:
    from crewai_tools import SerperDevTool, WebsiteSearchTool, FileReadTool
    print("✅ All tools imported successfully!")
    print("SerperDevTool:", SerperDevTool)
    print("WebsiteSearchTool:", WebsiteSearchTool)
except ImportError as e:
    print(f"❌ Import error: {e}")
    import crewai_tools
    available = [name for name in dir(crewai_tools) if 'Tool' in name and not name.startswith('_')]
    print(f"Available tools: {available}")