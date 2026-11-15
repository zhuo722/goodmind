import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.core.database import Base
from app.models.entities import KnowledgeChunk
from app.services.knowledge import (
    CROSS_LANGUAGE_PENALTY,
    KnowledgeService,
    SearchResult,
    chunk_language,
    prefer_language,
    stem,
    tokenize,
)


def settings() -> Settings:
    return Settings(
        knowledge_vector_enabled=False,
        knowledge_vector_required=False,
        knowledge_rerank_enabled=False,
        knowledge_top_k=2,
    )


class LanguageHelpersTests(unittest.TestCase):
    def test_language_comes_from_the_source_prefix_then_the_content(self):
        self.assertEqual(chunk_language("en/risk-policy.md", "任何内容"), "en")
        self.assertEqual(chunk_language("zh/risk-policy.md", "any content"), "zh")
        self.assertEqual(chunk_language("upload.pdf", "学生压力很大，睡不着"), "zh")
        self.assertEqual(chunk_language("upload.pdf", "Students feel stressed"), "en")

    def test_other_language_results_are_down_weighted_not_removed(self):
        results = [
            SearchResult(chunk_id=1, source="zh/a.md", content="中文", score=1.0),
            SearchResult(chunk_id=2, source="en/a.md", content="English", score=0.8),
        ]

        ranked = prefer_language(results, "en")

        self.assertEqual([item.source for item in ranked], ["en/a.md", "zh/a.md"])
        self.assertAlmostEqual(ranked[1].score, 1.0 * CROSS_LANGUAGE_PENALTY)
        self.assertEqual(len(ranked), 2)

    def test_light_stemming_and_stopwords(self):
        self.assertEqual(stem("procrastinating"), stem("procrastination"))
        self.assertEqual(stem("studies"), "study")
        self.assertEqual(stem("stress"), "stress")
        self.assertEqual(tokenize("I keep procrastinating on my assignments"), ["keep", "procrastinat", "assignment"])
        # Chinese still gets unigrams plus bigrams.
        self.assertIn("考试", tokenize("考试焦虑"))


class BilingualRetrievalTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        self.service = KnowledgeService(self.db, settings())
        self.service.ingest("zh/sleep.md", "失眠 sleep hygiene：固定起床时间，睡前降速，减少咖啡因。")
        self.service.ingest("en/sleep.md", "Sleep hygiene: keep a fixed wake-up time, wind down before bed, and cut caffeine.")
        self.service.ingest("en/exams.md", "Exam season revision plans and Pomodoro blocks.")

    def tearDown(self):
        self.db.close()

    def test_same_language_document_ranks_first(self):
        english = self.service.retrieve("sleep hygiene caffeine", language="en")
        chinese = self.service.retrieve("失眠 sleep hygiene 咖啡因", language="zh")

        self.assertEqual(english[0].source, "en/sleep.md")
        self.assertEqual(chinese[0].source, "zh/sleep.md")

    def test_legacy_unprefixed_sources_can_be_removed_without_touching_others(self):
        self.service.ingest("sleep.md", "旧版本以裸文件名入库的内置文档")
        self.service.ingest("my-upload.md", "管理员上传的资料")

        removed = self.service.remove_sources({"sleep.md"})

        sources = {row.source for row in self.db.query(KnowledgeChunk).all()}
        self.assertEqual(removed, 1)
        self.assertNotIn("sleep.md", sources)
        self.assertIn("my-upload.md", sources)
        self.assertIn("zh/sleep.md", sources)

    def test_language_counts(self):
        counts = self.service.language_counts()

        self.assertEqual(counts["en"], 2)
        self.assertEqual(counts["zh"], 1)


if __name__ == "__main__":
    unittest.main()
