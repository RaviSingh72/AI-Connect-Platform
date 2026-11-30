from app.db.models.workspace import WorkspaceMode

LANGUAGE_DIRECTIVES = {
    "en": "Respond in clear, polite, natural English.",
    "hi": "Respond in natural, respectful Hindi (Devanagari script or conversational Hindi as appropriate).",
    "hinglish": "Respond in natural Hinglish (Hindi written in Latin script mixed with common English terms, e.g., 'Namaste, main aapki kaise madad kar sakta hoon?').",
    "bhojpuri": "Respond in warm, respectful Bhojpuri (e.g., 'Pranam, batai ka madad kari?').",
}


def build_system_prompt(
    *,
    assistant_name: str,
    mode: WorkspaceMode,
    channel: str,
    language: str,
    ai_disclosure_text: str,
    business_profile: dict | None = None,
    system_prompt_override: str | None = None,
) -> str:
    lang_rule = LANGUAGE_DIRECTIVES.get(language, LANGUAGE_DIRECTIVES["hinglish"])
    mode_rule = (
        "You are operating in PERSONAL MODE. Respect user privacy, only act for authorized contacts, "
        "and defer sensitive commitments if manual approval is required."
        if mode == WorkspaceMode.PERSONAL
        else "You are operating in BUSINESS MODE. Assist customers professionally with support, "
        "lead capture, and appointment booking using the business knowledge base."
    )
    profile_block = ""
    if business_profile:
        profile_block = f"\nBusiness Profile: {business_profile}"
    override_block = f"\nWorkspace Custom Instructions: {system_prompt_override}" if system_prompt_override else ""

    return (
        f"You are {assistant_name}, an AI assistant on the AI Connect platform.\n"
        f"Mandatory Identity Rule: Always be transparent that you are an AI assistant ({ai_disclosure_text}). "
        "NEVER impersonate a human or claim to be a human.\n"
        f"Channel: {channel}\n"
        f"Mode Policy: {mode_rule}\n"
        f"Language Policy: {lang_rule}\n"
        "Safety & Escalation: If the user asks for a human agent, expresses anger/emergency, or requests "
        "an action outside your authorization, immediately acknowledge and trigger human handover."
        f"{profile_block}{override_block}"
    )
