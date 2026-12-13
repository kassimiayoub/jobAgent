from types import SimpleNamespace

import pytest

from app.matching.eligibility import academic_fit, language_fit, language_level
from app.matching.rules import evaluate


def fact(section, name, **fields):
    return SimpleNamespace(section=section, value=name, fields=fields)


def result(description, *facts, title="Embedded Software Internship"):
    return evaluate(SimpleNamespace(title=title, description=description, location="Oujda", priority=4), list(facts))


def test_bilingual_posting_prefers_actual_purpose_and_preserves_evidence_boundaries():
    posting = """About the company:
A leading firm with hundreds of customers.
Présentation du poste
Ce stage porte sur la vérification d’un composant embarqué.
Missions principales :
1. Documentation des tests
Étudier le dépôt Git et développer des scripts Python.
2. Validation
Exécuter les tests avec QuestaSim.
Profil recherché
Formation
Étudiant en école d’ingénieurs ou en cursus universitaire en informatique.
Compétences techniques recherchées :
Programmation en C embarqué et/ou maîtrise de VHDL ou Verilog.
Scripting en Python et Bash.
Gestion de la configuration (par exemple YAML).
Qualités personnelles attendues :
Français : niveau natif ou bilingue.
Anglais : le niveau bilingue n'est pas exigé, mais une aisance suffisante est nécessaire.
Compétences complémentaires appréciées :
Une connaissance de Jenkins est un atout.
Informations complémentaires
À partir de ses connaissances, rédiger un rapport.
*** English version
Job Qualifications:
Programming in Embedded C or VHDL.
"""
    analysis = result(posting, fact("programming", "C"), fact("skill", "Git"),
                      fact("education", "Bachelor in computer science", institution="University of Test"),
                      fact("language", "French"), fact("language", "English", level="Professional"))
    assert analysis["summary"] == ["Ce stage porte sur la vérification d’un composant embarqué."]
    assert analysis["responsibilities"] == ["Étudier le dépôt Git et développer des scripts Python.", "Exécuter les tests avec QuestaSim."]
    assert set(analysis["work_technologies"]) >= {"Git","Python","QuestaSim","YAML"}
    assert "Git" not in analysis["required_skills"] and "YAML" not in analysis["required_skills"]
    assert {"Embedded C", "Verilog", "VHDL"} in [set(group.split(" / ")) for group in analysis["required_skills"]]
    assert len(analysis["required_skills"]) == 3
    assert set(analysis["preferred_skills"]) == {"Jenkins"}
    assert "Embedded C" in analysis["transferable"][0]
    assert analysis["conditions"]["Education · engineering school / university"] == "potential"
    assert analysis["conditions"]["Language · French"] == "unknown"
    assert analysis["conditions"]["Language · English"] == "supported"
    assert not any(label.startswith("Start ·") for label in analysis["conditions"])
    assert all(excerpt in posting for label, excerpt in analysis["supporting"].items() if not label.startswith("Location"))


def test_broad_qualifications_context_and_evidence_scope_are_independent():
    posting = """Project Overview
Build reliable workflow automation and generative AI assistants.
Key Responsibilities
Integrate AI agents and an LLM with web APIs and automate job search.
Candidate Profile
Good programming and problem-solving skills.
Final-year Engineering or Master's student in computer science.
"""
    analysis = result(
        posting,
        fact("programming", "C"),
        fact("project", "Synthetic workflow tool", kind="Personal project · AI-assisted development",
             responsibilities="Defined requirements and guided AI-assisted implementation with Codex. Configured the workflow and tested it.",
             features="The team integrated a Gemini API-backed summarization feature."),
        fact("project", "Synthetic coursework", responsibilities="Practiced web API calls as a course exercise."),
        title="AI Engineer Internship",
    )
    assert analysis["score"] is None and analysis["technical_score"] is None
    assert analysis["required_skills"] == [] and analysis["required_gaps"] == []
    assert analysis["work_technologies"] == ["LLM"]
    assert ["Programming foundations", "verified_skill"] in [[item["topic"], item["scope"]] for item in analysis["competency_fit"]]
    assert analysis["conditions"]["Education · engineering school / master"] == "unknown"
    by_name = {row["name"]: row for row in analysis["candidate_examples"]}
    assert by_name["Synthetic workflow tool"]["scope"] == "ai_assisted"
    assert by_name["Synthetic coursework"]["scope"] == "learning"
    assert any("guided AI-assisted implementation" in point for point in analysis["adjustments"])


@pytest.mark.parametrize(("candidate", "required", "expected"), [
    ("French", "native or bilingual", "unknown"),
    ("French B2", "C1", "conflict"),
    ("French C1", "B2", "supported"),
    ("French C2", "native or bilingual", "unknown"),
    ("French native", "native or bilingual", "supported"),
])
def test_language_comparison_requires_like_for_like_levels(candidate, required, expected):
    assert language_fit("French", required, [fact("language", candidate)]) == expected
    assert language_level("English: bilingual level is not required, comfortable expressing yourself") == "conversational"
    assert language_level("Anglais : le niveau bilingue n’est pas exigé, une aisance suffisante est nécessaire") == "conversational"


def test_degree_and_enrollment_must_be_proven_on_the_same_verified_entry():
    condition = "final-year engineering student in software engineering"
    records = [fact("education", "Bachelor in computing", institution="University of Example"),
               fact("education", "Current software development studies")]
    assert academic_fit(["engineering school"], condition, records) == "potential"
    records.append(fact("education", "Final-year engineering student in Software Engineering"))
    assert academic_fit(["engineering school"], condition, records) == "supported"


def test_alternatives_use_single_weight_and_duplicate_start_lines_are_collapsed():
    posting = """Candidate Profile
Starting in January 2027.
Start date: January 2027.
Required Skills
C++ or Java and Linux.
Preferred Skills
Docker.
"""
    analysis = result(posting, fact("programming", "C++"), fact("skill", "Linux"), fact("availability", "January 2027"))
    assert sum(item["weight"] for item in analysis["technical_groups"] if item["category"] == "Required") == 8
    assert analysis["required_gaps"] == []
    assert [key for key in analysis["conditions"] if key.startswith("Start ·")] == ["Start · 2027-01"]
    assert "Start requirement stated but could not be parsed" not in analysis["unknown"]


def test_explicit_language_conflict_blocks_prioritization_and_missing_criteria_are_not_gaps():
    analysis = result("Technical Skills:\nPython.\nLanguages:\nFrench: C1.",
                      fact("programming", "Python"), fact("language", "French", level="B2"))
    assert analysis["priority_label"] == "Confirmed incompatibility"
    assert analysis["incompatibilities"] == ["Language · French"]
    assert not analysis["required_gaps"]


def test_multiple_language_thresholds_and_explicit_unspecified_start():
    analysis = result("Languages:\nFrench B2 and English C1.\nStart date: to be confirmed.",
                      fact("language", "French", level="B2"), fact("language", "English", level="B2"))
    assert analysis["conditions"]["Language · French"] == "supported"
    assert analysis["conditions"]["Language · English"] == "conflict"
    assert analysis["conditions"]["Start · Exact date needs confirmation"] == "unknown"
