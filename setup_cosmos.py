from azure.cosmos import CosmosClient, PartitionKey
from dotenv import load_dotenv
import os

load_dotenv()

# Load from .env
endpoint = os.getenv('AZURE_COSMOS_ENDPOINT')
key = os.getenv('AZURE_COSMOS_KEY')

# Connect
client = CosmosClient(endpoint, key)

# Create database
database = client.create_database_if_not_exists(id='ProtoGuideDB')

# Create container (partition key for scalability)
container = database.create_container_if_not_exists(
    id='rag-embeddings',
    partition_key=PartitionKey(path='/id')  # Simple partition for embeddings
)

print('Database and container created!')