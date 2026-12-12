# Foundry Crew

A one-agent CrewAI project that explains a topic using a Microsoft Foundry chat deployment. Both the crew and the connection check load the same endpoint, deployment name, and resource API key.

## Setup

From this directory, install the Python 3.12 project with uv and create your local configuration.

```sh
uv sync
cp .env.example .env
```

Edit `.env` using the values from your Foundry deployment. Set `FOUNDRY_BASE_URL` to the resource's v1 URL, such as `https://my-resource.services.ai.azure.com/openai/v1/`. Set `FOUNDRY_MODEL_DEPLOYMENT` to the deployment name and `FOUNDRY_API_KEY` to the resource key. Choose a deployment that supports Chat Completions. Exported environment variables take precedence over `.env`. [Microsoft Foundry v1 API documentation](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/api-version-lifecycle?tabs=key)

## Test the connection

```sh
uv run test-connection
```

The check sends one short chat request and exits with status 0 when the deployment returns text. Status 2 indicates a configuration error. Status 1 indicates a failed request or empty reply.

## Run the crew

```sh
uv run run_crew "how solar panels generate electricity"
```

The topic is optional. Customize the agent and task in `src/foundry_crew/crew.py`.
