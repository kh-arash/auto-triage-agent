from app.agent.schemas import GitHubIssueDraft, GitHubIssueResult
from app.integrations.github import GitHubIntegrationError


class FakeGitHubIssueClient:
    def __init__(self, should_fail: bool = False):
        self.should_fail = should_fail
        self.created_issues: list[GitHubIssueDraft] = []

    async def create_issue(
        self,
        *,
        run_id: str,
        draft: GitHubIssueDraft,
    ) -> GitHubIssueResult:
        if self.should_fail:
            raise GitHubIntegrationError("Fake GitHub issue creation failed")

        self.created_issues.append(draft)

        return GitHubIssueResult(
            issue_number=1,
            issue_url="https://api.github.com/repos/test/test/issues/1",
            html_url="https://github.com/test/test/issues/1",
        )
