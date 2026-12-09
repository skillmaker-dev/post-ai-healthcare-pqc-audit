"""
Builds the reproducible 380-endpoint Post-AI Healthcare PQC Audit dataset (data/endpoints_full.csv).

Cohorts:
  1. hospital_fhir_api (n=200): Deterministically sampled unique production hospital
     HL7 FHIR R4 hostnames from Epic's official public R4 endpoint directory
     (https://open.epic.com/Endpoints/R4).
  2. healthcare_ai_llm (n=75): Real foundation LLM APIs (HIPAA BAA), ambient clinical
     scribes, clinical decision support AI, medical imaging/pathology AI, and genomics AI.
  3. telehealth_digital_health (n=65): Real virtual care, mental-health telehealth,
     remote patient monitoring (RPM), digital pharmacy, and EHR SaaS platforms.
  4. hospital_web_portal (n=40): Major US & international academic medical center and
     national health system public web portals (for direct comparison against clinical FHIR APIs).

Usage:
  python scripts/build_dataset.py
"""

from __future__ import annotations

import csv
import json
import random
import urllib.parse
import urllib.request
from pathlib import Path

EPIC_R4_URL = "https://open.epic.com/Endpoints/R4"
SEED = 20261203

HEALTHCARE_AI_LLM = [
    # Foundation LLM APIs (HIPAA-eligible / widely used in clinical AI)
    ("OpenAI API", "api.openai.com", "foundation_llm_api", "US"),
    ("Anthropic API", "api.anthropic.com", "foundation_llm_api", "US"),
    ("Google Gemini API", "generativelanguage.googleapis.com", "foundation_llm_api", "US"),
    ("Cohere API", "api.cohere.com", "foundation_llm_api", "CA"),
    ("Mistral AI API", "api.mistral.ai", "foundation_llm_api", "FR"),
    ("Groq API", "api.groq.com", "foundation_llm_api", "US"),
    ("Together AI API", "api.together.xyz", "foundation_llm_api", "US"),
    ("Perplexity API", "api.perplexity.ai", "foundation_llm_api", "US"),
    ("Hugging Face", "huggingface.co", "foundation_llm_api", "US"),
    ("AWS Bedrock Docs/Console", "bedrock.us-east-1.amazonaws.com", "foundation_llm_api", "US"),
    # Ambient Clinical Scribes & Documentation AI
    ("Abridge", "www.abridge.com", "ambient_clinical_scribe", "US"),
    ("Ambience Healthcare", "www.ambiencehealthcare.com", "ambient_clinical_scribe", "US"),
    ("Nabla", "www.nabla.com", "ambient_clinical_scribe", "US"),
    ("Suki AI", "www.suki.ai", "ambient_clinical_scribe", "US"),
    ("Augmedix", "www.augmedix.com", "ambient_clinical_scribe", "US"),
    ("DeepScribe", "www.deepscribe.ai", "ambient_clinical_scribe", "US"),
    ("Heidi Health", "www.heidihealth.com", "ambient_clinical_scribe", "AU"),
    ("Freed AI", "www.getfreed.ai", "ambient_clinical_scribe", "US"),
    ("Nuance / Microsoft Dragon", "www.nuance.com", "ambient_clinical_scribe", "US"),
    ("Corti AI", "www.corti.ai", "ambient_clinical_scribe", "DK"),
    ("Commure", "www.commure.com", "ambient_clinical_scribe", "US"),
    ("Notable Health", "www.notablehealth.com", "ambient_clinical_scribe", "US"),
    ("Regard AI", "regard.com", "ambient_clinical_scribe", "US"),
    ("Sunoh AI", "sunoh.ai", "ambient_clinical_scribe", "US"),
    ("Twofold Health", "www.trytwofold.com", "ambient_clinical_scribe", "US"),
    # Clinical LLM Agents & Clinical Decision Support (CDS)
    ("Hippocratic AI", "www.hippocraticai.com", "clinical_llm_agent", "US"),
    ("OpenEvidence", "www.openevidence.com", "clinical_decision_support", "US"),
    ("Glass Health", "glass.health", "clinical_decision_support", "US"),
    ("Ada Health", "ada.com", "clinical_decision_support", "DE"),
    ("K Health", "khealth.com", "clinical_decision_support", "US"),
    ("Infermedica", "infermedica.com", "clinical_decision_support", "PL"),
    ("Symptomate", "symptomate.com", "clinical_decision_support", "PL"),
    ("Kahuna / Doximity", "www.doximity.com", "clinical_decision_support", "US"),
    ("UpToDate / Wolters Kluwer", "www.uptodate.com", "clinical_decision_support", "US"),
    ("Isabel Healthcare", "www.isabelhealthcare.com", "clinical_decision_support", "UK"),
    ("Curai Health", "curaihealth.com", "clinical_llm_agent", "US"),
    ("Merative", "www.merative.com", "clinical_decision_support", "US"),
    ("Pieces Technologies", "piecestech.com", "clinical_llm_agent", "US"),
    ("SmarterDx", "www.smarterdx.com", "clinical_decision_support", "US"),
    ("Qventus", "www.qventus.com", "clinical_operations_ai", "US"),
    ("LeanTaaS", "leantaas.com", "clinical_operations_ai", "US"),
    ("Olive / Waystar", "www.waystar.com", "clinical_operations_ai", "US"),
    ("Akasa", "akasa.com", "clinical_operations_ai", "US"),
    ("Cohere Health", "www.coherehealth.com", "clinical_operations_ai", "US"),
    ("CodaMetrix", "www.codametrix.com", "clinical_operations_ai", "US"),
    # Medical Imaging, Radiology & Pathology AI (FDA-cleared)
    ("Viz.ai", "www.viz.ai", "medical_imaging_ai", "US"),
    ("Aidoc", "www.aidoc.com", "medical_imaging_ai", "IL"),
    ("Qure.ai", "www.qure.ai", "medical_imaging_ai", "IN"),
    ("Lunit", "www.lunit.io", "medical_imaging_ai", "KR"),
    ("Paige AI", "paige.ai", "medical_imaging_ai", "US"),
    ("PathAI", "www.pathai.com", "medical_imaging_ai", "US"),
    ("Rad AI", "www.radai.com", "medical_imaging_ai", "US"),
    ("Butterfly Network", "www.butterflynetwork.com", "medical_imaging_ai", "US"),
    ("HeartFlow", "www.heartflow.com", "medical_imaging_ai", "US"),
    ("Cleerly", "cleerlyhealth.com", "medical_imaging_ai", "US"),
    ("Subtle Medical", "subtlemedical.com", "medical_imaging_ai", "US"),
    ("RapidAI", "www.rapidai.com", "medical_imaging_ai", "US"),
    ("Harrison.ai", "harrison.ai", "medical_imaging_ai", "AU"),
    ("Annalise.ai", "annalise.ai", "medical_imaging_ai", "AU"),
    ("Gleamer", "www.gleamer.ai", "medical_imaging_ai", "FR"),
    ("Proscia", "proscia.com", "medical_imaging_ai", "US"),
    # Precision Medicine, Genomics & Clinical Trial AI
    ("Tempus AI", "www.tempus.com", "genomics_precision_ai", "US"),
    ("Flatiron Health", "flatiron.com", "genomics_precision_ai", "US"),
    ("Foundation Medicine", "www.foundationmedicine.com", "genomics_precision_ai", "US"),
    ("Guardant Health", "guardanthealth.com", "genomics_precision_ai", "US"),
    ("Natera", "www.natera.com", "genomics_precision_ai", "US"),
    ("Color Health", "www.color.com", "genomics_precision_ai", "US"),
    ("Freenome", "www.freenome.com", "genomics_precision_ai", "US"),
    ("GRAIL", "grail.com", "genomics_precision_ai", "US"),
    ("Recursion Pharmaceuticals", "www.recursion.com", "genomics_precision_ai", "US"),
    ("Insilico Medicine", "insilico.com", "genomics_precision_ai", "HK"),
    ("Owkin", "www.owkin.com", "genomics_precision_ai", "FR"),
    ("ConcertAI", "www.concertai.com", "genomics_precision_ai", "US"),
    ("Komodo Health", "www.komodohealth.com", "genomics_precision_ai", "US"),
    ("TriNetX", "trinetx.com", "genomics_precision_ai", "US"),
]

TELEHEALTH_DIGITAL_HEALTH = [
    # Virtual Care & Telehealth
    ("Teladoc Health", "www.teladochealth.com", "virtual_care", "US"),
    ("Amwell", "business.amwell.com", "virtual_care", "US"),
    ("Doxy.me", "doxy.me", "virtual_care", "US"),
    ("MDLIVE", "www.mdlive.com", "virtual_care", "US"),
    ("Doctor On Demand", "doctorondemand.com", "virtual_care", "US"),
    ("Included Health", "includedhealth.com", "virtual_care", "US"),
    ("One Medical", "www.onemedical.com", "virtual_care", "US"),
    ("Carbon Health", "carbonhealth.com", "virtual_care", "US"),
    ("Ro Health", "ro.co", "virtual_care", "US"),
    ("Hims & Hers", "www.hims.com", "virtual_care", "US"),
    ("PlushCare", "plushcare.com", "virtual_care", "US"),
    ("Sesame Care", "sesamecare.com", "virtual_care", "US"),
    ("Maven Clinic", "www.mavenclinic.com", "virtual_care", "US"),
    ("Tia Health", "asktia.com", "virtual_care", "US"),
    ("Kindbody", "kindbody.com", "virtual_care", "US"),
    ("Kry / Livi", "www.kry.se", "virtual_care", "SE"),
    ("Doctolib", "www.doctolib.fr", "virtual_care", "FR"),
    ("Zocdoc", "www.zocdoc.com", "virtual_care", "US"),
    ("Practo", "www.practo.com", "virtual_care", "IN"),
    ("Halodoc", "www.halodoc.com", "virtual_care", "ID"),
    # Mental Health Telehealth (High Longitudinal PHI Sensitivity)
    ("BetterHelp", "www.betterhelp.com", "mental_health_telehealth", "US"),
    ("Talkspace", "www.talkspace.com", "mental_health_telehealth", "US"),
    ("Lyra Health", "www.lyrahealth.com", "mental_health_telehealth", "US"),
    ("Spring Health", "www.springhealth.com", "mental_health_telehealth", "US"),
    ("Headway", "headway.co", "mental_health_telehealth", "US"),
    ("Alma", "helloalma.com", "mental_health_telehealth", "US"),
    ("Grow Therapy", "growtherapy.com", "mental_health_telehealth", "US"),
    ("Rula Health", "www.rula.com", "mental_health_telehealth", "US"),
    ("Brightside Health", "www.brightside.com", "mental_health_telehealth", "US"),
    ("Cerebral", "cerebral.com", "mental_health_telehealth", "US"),
    ("SimplePractice", "www.simplepractice.com", "mental_health_telehealth", "US"),
    ("Headspace Health", "www.headspace.com", "mental_health_telehealth", "US"),
    ("Calm Health", "www.calm.com", "mental_health_telehealth", "US"),
    ("Woebot Health", "woebothealth.com", "mental_health_telehealth", "US"),
    ("Quartet Health", "www.quartethealth.com", "mental_health_telehealth", "US"),
    # Remote Patient Monitoring (RPM) & Chronic Care
    ("Omada Health", "www.omadahealth.com", "rpm_chronic_care", "US"),
    ("Virta Health", "www.virtahealth.com", "rpm_chronic_care", "US"),
    ("Hinge Health", "www.hingehealth.com", "rpm_chronic_care", "US"),
    ("Sword Health", "swordhealth.com", "rpm_chronic_care", "US"),
    ("Noom", "www.noom.com", "rpm_chronic_care", "US"),
    ("Dexcom", "www.dexcom.com", "rpm_chronic_care", "US"),
    ("iRhythm Technologies", "www.irhythmtech.com", "rpm_chronic_care", "US"),
    ("Biofourmis", "www.biofourmis.com", "rpm_chronic_care", "US"),
    ("AliveCor", "www.alivecor.com", "rpm_chronic_care", "US"),
    ("Withings", "www.withings.com", "rpm_chronic_care", "FR"),
    ("Oura Health", "ouraring.com", "rpm_chronic_care", "FI"),
    ("WHOOP", "www.whoop.com", "rpm_chronic_care", "US"),
    ("ResMed", "www.resmed.com", "rpm_chronic_care", "US"),
    ("Tandem Diabetes", "www.tandemdiabetes.com", "rpm_chronic_care", "US"),
    ("Insulet", "www.insulet.com", "rpm_chronic_care", "US"),
    # Digital Pharmacy & EHR / Health-Tech SaaS
    ("GoodRx", "www.goodrx.com", "digital_pharmacy", "US"),
    ("Alto Pharmacy", "www.alto.com", "digital_pharmacy", "US"),
    ("Capsule Pharmacy", "www.capsule.com", "digital_pharmacy", "US"),
    ("Cost Plus Drugs", "www.costplusdrugs.com", "digital_pharmacy", "US"),
    ("Amazon Pharmacy", "pharmacy.amazon.com", "digital_pharmacy", "US"),
    ("athenahealth", "www.athenahealth.com", "ehr_saas", "US"),
    ("Veeva Systems", "www.veeva.com", "ehr_saas", "US"),
    ("Veradigm", "www.veradigm.com", "ehr_saas", "US"),
    ("eClinicalWorks", "www.eclinicalworks.com", "ehr_saas", "US"),
    ("NextGen Healthcare", "www.nextgen.com", "ehr_saas", "US"),
    ("DrChrono", "www.drchrono.com", "ehr_saas", "US"),
    ("Healthie", "www.gethealthie.com", "ehr_saas", "US"),
    ("Particle Health", "www.particlehealth.com", "ehr_saas", "US"),
    ("Redox Engine", "www.redoxengine.com", "ehr_saas", "US"),
    ("Health Gorilla", "www.healthgorilla.com", "ehr_saas", "US"),
]

HOSPITAL_WEB_PORTALS = [
    ("Mayo Clinic", "www.mayoclinic.org", "academic_medical_center", "US"),
    ("Cleveland Clinic", "my.clevelandclinic.org", "academic_medical_center", "US"),
    ("Johns Hopkins Medicine", "www.hopkinsmedicine.org", "academic_medical_center", "US"),
    ("Mass General Brigham", "www.massgeneralbrigham.org", "academic_medical_center", "US"),
    ("Stanford Health Care", "stanfordhealthcare.org", "academic_medical_center", "US"),
    ("UCLA Health", "www.uclahealth.org", "academic_medical_center", "US"),
    ("UCSF Health", "www.ucsfhealth.org", "academic_medical_center", "US"),
    ("NYU Langone Health", "nyulangone.org", "academic_medical_center", "US"),
    ("Mount Sinai Health System", "www.mountsinai.org", "academic_medical_center", "US"),
    ("NewYork-Presbyterian", "www.nyp.org", "academic_medical_center", "US"),
    ("Cedars-Sinai", "www.cedars-sinai.org", "academic_medical_center", "US"),
    ("Northwestern Medicine", "www.nm.org", "academic_medical_center", "US"),
    ("Penn Medicine", "www.pennmedicine.org", "academic_medical_center", "US"),
    ("Michigan Medicine", "www.uofmhealth.org", "academic_medical_center", "US"),
    ("Duke Health", "www.dukehealth.org", "academic_medical_center", "US"),
    ("MD Anderson Cancer Center", "www.mdanderson.org", "academic_medical_center", "US"),
    ("Memorial Sloan Kettering", "www.mskcc.org", "academic_medical_center", "US"),
    ("Boston Children's Hospital", "www.childrenshospital.org", "academic_medical_center", "US"),
    ("CHOP", "www.chop.edu", "academic_medical_center", "US"),
    ("Mayo Clinic Health System", "www.mayoclinichealthsystem.org", "academic_medical_center", "US"),
    ("Kaiser Permanente", "healthy.kaiserpermanente.org", "integrated_health_system", "US"),
    ("HCA Healthcare", "hcahealthcare.com", "integrated_health_system", "US"),
    ("CommonSpirit Health", "www.commonspirit.org", "integrated_health_system", "US"),
    ("Ascension Health", "healthcare.ascension.org", "integrated_health_system", "US"),
    ("Providence Health", "www.providence.org", "integrated_health_system", "US"),
    ("Intermountain Health", "intermountainhealthcare.org", "integrated_health_system", "US"),
    ("Geisinger Health", "www.geisinger.org", "integrated_health_system", "US"),
    ("Sutter Health", "www.sutterhealth.org", "integrated_health_system", "US"),
    ("UPMC", "www.upmc.com", "integrated_health_system", "US"),
    ("Baylor Scott & White", "www.bswhealth.com", "integrated_health_system", "US"),
    ("NHS UK", "www.nhs.uk", "national_health_system", "UK"),
    ("Charite Berlin", "www.charite.de", "academic_medical_center", "DE"),
    ("Karolinska University Hospital", "www.karolinska.se", "academic_medical_center", "SE"),
    ("AP-HP Paris", "www.aphp.fr", "academic_medical_center", "FR"),
    ("Toronto General / UHN", "www.uhn.ca", "academic_medical_center", "CA"),
    ("SickKids Toronto", "www.sickkids.ca", "academic_medical_center", "CA"),
    ("SingHealth", "www.singhealth.com.sg", "academic_medical_center", "SG"),
    ("Sheba Medical Center", "www.shebaonline.org", "academic_medical_center", "IL"),
    ("Epic FHIR Sandbox", "fhir.epic.com", "fhir_reference_server", "US"),
    ("HAPI FHIR Public Server", "hapi.fhir.org", "fhir_reference_server", "CA"),
]


def fetch_epic_fhir_endpoints(target_n: int = 200) -> list[tuple[str, str, str, str]]:
    req = urllib.request.Request(
        EPIC_R4_URL,
        headers={"User-Agent": "PostAI-Healthcare-PQC-Audit/1.0 (Academic Research)"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        bundle = json.loads(resp.read().decode("utf-8"))

    by_host: dict[str, str] = {}
    for entry in bundle.get("entry", []):
        res = entry.get("resource", {})
        name = (res.get("name") or "").strip()
        addr = (res.get("address") or "").strip()
        if not addr:
            continue
        parsed = urllib.parse.urlparse(addr)
        host = (parsed.hostname or "").strip().lower()
        if not host or "." not in host:
            continue
        if host not in by_host:
            by_host[host] = name

    hosts_sorted = sorted(by_host.items())
    rng = random.Random(SEED)
    if len(hosts_sorted) > target_n:
        sampled = rng.sample(hosts_sorted, target_n)
        sampled.sort()
    else:
        sampled = hosts_sorted

    return [(org, host, "production_hl7_fhir_r4", "US") for host, org in sampled]


def main() -> None:
    epic_fhir = fetch_epic_fhir_endpoints(200)
    rows: list[dict] = []
    seen_domains: set[str] = set()

    def add_group(items: list[tuple[str, str, str, str]], cohort: str, prefix: str, note: str) -> None:
        idx = 1
        for org, dom, subcat, country in items:
            d = dom.strip().lower()
            if d in seen_domains:
                continue
            seen_domains.add(d)
            rows.append({
                "endpoint_id": f"{prefix}-{idx:03d}",
                "organization": org,
                "domain": d,
                "port": 443,
                "cohort": cohort,
                "sub_category": subcat,
                "country": country,
                "notes": note,
            })
            idx += 1

    add_group(epic_fhir, "hospital_fhir_api", "FHIR", "Official Epic R4 public hospital FHIR endpoint directory")
    add_group(HEALTHCARE_AI_LLM, "healthcare_ai_llm", "AI", "Healthcare AI / Clinical LLM / Imaging AI platform")
    add_group(TELEHEALTH_DIGITAL_HEALTH, "telehealth_digital_health", "TELE", "Telehealth / Mental Health / RPM / Digital Health platform")
    add_group(HOSPITAL_WEB_PORTALS, "hospital_web_portal", "PORTAL", "Major hospital / health-system public web portal")

    out_path = Path("data/endpoints_full.csv")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    from collections import Counter
    counts = Counter(r["cohort"] for r in rows)
    print(f"Wrote {len(rows)} unique endpoints to {out_path}")
    for c, n in sorted(counts.items()):
        print(f"  {c:<28}: {n}")


if __name__ == "__main__":
    main()
