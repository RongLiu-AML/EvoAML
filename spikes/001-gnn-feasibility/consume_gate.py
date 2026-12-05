#!/usr/bin/env python3
"""Create the immutable Stage 2 consumption tag and unique ref."""
import json
import os
import urllib.request


def _post(opener, url, token, payload):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}"},
        method="POST",
    )
    with opener(request) as response:
        return json.load(response)


def consume(repository, token, seal_sha, approved_sha, protocol_hash, commitment, opener=urllib.request.urlopen):
    if seal_sha != approved_sha:
        raise RuntimeError("dispatch SHA is not the independently approved seal")
    api = f"https://api.github.com/repos/{repository}/git"
    message = "\n".join([
        f"approved_seal_sha={approved_sha}",
        f"protocol_sha256={protocol_hash}",
        f"bundle_commitment_sha256={commitment}",
    ])
    tag = _post(opener, f"{api}/tags", token, {
        "tag": "m2b-stage2-v1-consumed", "message": message,
        "object": approved_sha, "type": "commit",
    })
    return _post(opener, f"{api}/refs", token, {
        "ref": "refs/tags/m2b-stage2-v1-consumed", "sha": tag["sha"],
    })


def main():
    if os.environ.get("GITHUB_RUN_ATTEMPT") != "1":
        raise RuntimeError("rerun cannot consume the held-out bundle")
    consume(
        os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"],
        os.environ["GITHUB_SHA"], os.environ["APPROVED_SEAL_SHA"],
        os.environ["PROTOCOL_SHA256"], os.environ["BUNDLE_COMMITMENT_SHA256"],
    )


if __name__ == "__main__":
    main()
