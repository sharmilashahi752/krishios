"""Load the starter knowledge base (shared with every farm) for Krishi Copilot.
Re-running replaces the starter documents and rebuilds embeddings."""
from pathlib import Path

from django.core.management.base import BaseCommand

from copilot import rag
from copilot.models import KnowledgeDocument

HERE = Path(__file__).resolve().parents[2] / "knowledge"
SOURCE = "KrishiOS starter notes (general guidance, to be reviewed by an agronomist)"


class Command(BaseCommand):
    help = "Create or refresh the shared starter documents."

    def handle(self, *args, **opts):
        from vision.models import Disease

        docs = []
        for p in sorted(HERE.glob("*.md")):
            text = p.read_text(encoding="utf-8")
            lines = text.splitlines()
            title = lines[0].lstrip("# ").split(" (")[0] if lines[0].startswith("#") else p.stem
            # A "Source: ..." line under the title names the publication the guide was summarised from.
            source = next((l[len("Source:"):].strip() for l in lines[1:4] if l.startswith("Source:")), SOURCE)
            docs.append((title, text, p.name, source))
        lines = ["# Disease library", ""]
        for d in Disease.objects.select_related("crop").filter(is_healthy=False):
            lines.append(f"## {d.crop.name if d.crop else ''} {d.name} ({d.pathogen})\n"
                         f"Symptoms: {d.symptoms}\n\nWhat to do: {d.management}\n\nPrevention: {d.prevention}\n")
        if len(lines) > 2:
            docs.append(("Disease library", "\n".join(lines), "disease_library.md", SOURCE))
        for title, text, name, source in docs:
            KnowledgeDocument.objects.filter(organization__isnull=True, title=title).delete()
            doc = KnowledgeDocument.objects.create(title=title, source=source[:255])
            rag.ingest(doc, text.encode("utf-8"), name)
            self.stdout.write(f"{title}: {doc.chunk_count} chunks, embedded={doc.embedded}")
