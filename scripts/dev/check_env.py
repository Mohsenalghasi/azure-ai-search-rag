from dotenv import load_dotenv
import os, pathlib
load_dotenv(pathlib.Path(".env").resolve(), override=True)
for k in ["AZURE_SEARCH_ENDPOINT","AZURE_SEARCH_API_KEY","AZURE_SEARCH_INDEX",
          "AZURE_OPENAI_ENDPOINT","AZURE_OPENAI_API_KEY","AZURE_OPENAI_DEPLOYMENT_EMBED","EMBED_DIM"]:
    v = os.getenv(k)
    print(k, "=", v if k.endswith("_ENDPOINT") else ("SET" if v else "MISSING"))
