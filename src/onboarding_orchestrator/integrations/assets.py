"""Brand asset checklist and folder manifest."""

from __future__ import annotations

from dataclasses import dataclass

from onboarding_orchestrator.config import Settings
from onboarding_orchestrator.models import AssetFolder, AssetManifest, Client, IntegrationResult
from onboarding_orchestrator.integrations import http as http_client


@dataclass(frozen=True)
class AssetSpec:
    item_id: str
    name: str
    description: str
    accepted_types: tuple[str, ...]


ASSET_SPECS: tuple[AssetSpec, ...] = (
    AssetSpec(
        "logo_files",
        "Logo files",
        "Primary logo, secondary logo, icon, and light and dark versions when they exist.",
        ("svg", "ai", "eps", "png", "pdf"),
    ),
    AssetSpec(
        "brand_guidelines",
        "Brand Guidelines",
        "Colors, typography, logo usage, and voice notes.",
        ("pdf", "pptx"),
    ),
    AssetSpec(
        "photos",
        "Photos",
        "Location, team, product, and previous campaign photography.",
        ("jpg", "jpeg", "png", "webp"),
    ),
    AssetSpec(
        "videos",
        "Videos",
        "Brand films, testimonials, and b-roll.",
        ("mp4", "mov"),
    ),
    AssetSpec(
        "other_marketing_materials",
        "Other Marketing Materials",
        "Previous ads, offers, one-pagers, and any other reference files.",
        ("pdf", "pptx", "zip", "docx"),
    ),
)


class AssetCollection:
    """Build the folder manifest. This step has no external API."""

    def __init__(self, settings: Settings, dry_run: bool) -> None:
        self.settings = settings
        self.dry_run = dry_run

    def build(self, client: Client, client_id: str) -> AssetManifest:
        root = f"clients/{client_id}"
        folders = [
            AssetFolder(
                item_id=spec.item_id,
                name=spec.name,
                path=f"{root}/{spec.name}",
                description=spec.description,
                accepted_types=list(spec.accepted_types),
                required=True,
            )
            for spec in ASSET_SPECS
        ]
        return AssetManifest(
            client_id=client_id,
            business_name=client.business_name,
            root=root,
            folders=folders,
            checklist=[f"Upload {spec.name}" for spec in ASSET_SPECS],
        )

    def as_result(self, manifest: AssetManifest) -> IntegrationResult:
        payload = manifest.model_dump(mode="json")
        return IntegrationResult(
            provider="assets",
            action="build_manifest",
            dry_run=self.dry_run,
            summary="Build the brand asset folder manifest and upload checklist.",
            request=http_client.request_record(
                method="LOCAL",
                url=f"file://{manifest.root}",
                headers={},
                json_body=payload,
            ),
            response={"folders": len(manifest.folders), "dry_run": self.dry_run},
        )
