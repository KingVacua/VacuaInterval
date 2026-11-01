# Writing pipeline environment setup

Status: PREPARATORY CONFIGURATION ONLY. No API key is installed; no writer runtime is deployed; no paid request is authorized or executed by this commit. Pipeline code and sample records are not included in this configuration batch.

## Scope
Repository: KingVacua/VacuaInterval. Integration branch: book-vacua/writing-pipeline-integration. Do not modify the existing Render bridge service srv-dbigkn1srm7s73blqr2g or its environment to enable writing. No Render service is provisioned by these files.

## Secret handling
Use VACUA_LLM_API_KEY as the secret variable name. Enter the real key privately into the chosen writer runtime's environment/secret settings, after that runtime is resolved and approved. Do not paste keys into chat, commit them, or include them in confirmation drafts. The connector's OAuth connection is not an LLM API credential. Never replace an unknown existing secret or retrieve its value to check presence. The .env.example file is documentation, not an active secret file, and .env files are not automatically loaded by the pipeline.

## Nonsecret settings
The staged configuration uses OpenAI's API base https://api.openai.com/v1 and gpt-4.1-mini, following the prior walkthrough. Verify account access and adapter compatibility before live use. Three calls per batch, 1200 output tokens per call and 100000 prompt bytes are limits, not a dollar-spending guarantee. Word budget is 250 per scene. Network requests require the pipeline's explicit --allow-network flag; a TOML file alone starts nothing.

## Required adapter review
Before live use, review providers.py for the selected service. The prior walkthrough proposed max_completion_tokens, response_format={type:json_object}, and store=false for the OpenAI request body. These files do not install that patch. API-level JSON mode does not prove semantic continuity. Run the tests against the actual committed code.

## Activation sequence
1. Commit and test the pipeline code and reviewed source packet on this integration branch.
2. Copy config.live.example.toml to local/untracked config.live.toml; choose a fresh run directory.
3. Resolve and approve a dedicated execution target; persistent output storage and access controls need review before deployment.
4. Enter the API key privately in that target's environment. No key is created or supplied by this repository.
5. Validate source records and inspect prepared prompts without network access.
6. Review privacy, model access, costs, and the exact first live request before enabling generation.
7. Verify results without exposing the key. Generated output remains OPEN_DRAFT_REQUIRES_REVIEW.

No automatic deployment, scheduling, canon update or secret provisioning is implied by saving this configuration.
