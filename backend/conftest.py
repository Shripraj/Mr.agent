import os, sys, tempfile, pathlib
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(); os.environ["GROQ_API_KEY"] = ""   # tests never call the network
sys.path.insert(0, str(pathlib.Path(__file__).parent))
