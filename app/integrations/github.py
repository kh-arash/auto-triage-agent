import httpx

from app.agent.schemas import GitHubIssueDraft, GitHubIssueResult
from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class GitHubIntegrationError(Exception):
    pass


class GitHubIssueClient:
    def __init__(self):
        self.settings = get_settings()

    def _validate_settings(self) -> None:
        if not self.settings.github_enabled:
            raise GitHubIntegrationError("GitHub integration is disabled.")

        if not self.settings.github_token:
            raise GitHubIntegrationError("GITHUB_TOKEN is missing.")

        if not self.settings.github_owner:
            raise GitHubIntegrationError("GITHUB_OWNER is missing.")

        if not self.settings.github_repo:
            raise GitHubIntegrationError("GITHUB_REPO is missing.")

    async def create_issue(
        self,
        *,
        run_id: str,
        draft: GitHubIssueDraft,
    ) -> GitHubIssueResult:
        self._validate_settings()

        url = f"{self.settings.github_api_url}/repos/{self.settings.github_owner}/{self.settings.github_repo}/issues"

        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.settings.github_token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        payload = {
            "title": draft.title,
            "body": draft.body,
            "labels": draft.labels,
        }

        log = logger.bind(
            run_id=run_id,
            integration="github",
            owner=self.settings.github_owner,
            repo=self.settings.github_repo,
        )

        log.info(
            "github_issue_create_started",
            title=draft.title,
            labels=draft.labels,
        )

        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(url, headers=headers, json=payload)

        if response.status_code not in (200, 201):
            log.error(
                "github_issue_create_failed",
                status_code=response.status_code,
                response_body=response.text,
            )
            raise GitHubIntegrationError(
                f"GitHub issue creation failed with status {response.status_code}: {response.text}"
            )

        data = response.json()

        result = GitHubIssueResult(
            issue_number=data["number"],
            issue_url=data["url"],
            html_url=data["html_url"],
        )

        log.info(
            "github_issue_created",
            issue_number=result.issue_number,
            html_url=result.html_url,
        )

        return result
