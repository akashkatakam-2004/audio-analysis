from .models import Call, Parent


def parent_out(parent: Parent) -> dict:
    return {
        "id": parent.id,
        "name": parent.name,
        "phone": parent.phone,
        "student_name": parent.student_name,
        "counselor_id": parent.counselor_id,
        "notes": parent.notes,
        "created_at": parent.created_at,
        "counselor_name": parent.counselor.name if parent.counselor else None,
    }


def call_out(call: Call) -> dict:
    report = call.report
    return {
        "id": call.id,
        "parent_id": call.parent_id,
        "counselor_id": call.counselor_id,
        "started_at": call.started_at,
        "duration_seconds": call.duration_seconds,
        "audio_path": call.audio_path,
        "status": call.status,
        "source": call.source,
        "error": call.error,
        "parent_name": call.parent.name if call.parent else None,
        "parent_phone": call.parent.phone if call.parent else None,
        "student_name": call.parent.student_name if call.parent else None,
        "counselor_name": call.counselor.name if call.counselor else None,
        "report_score": report.score if report else None,
        # Nested report object for 12-section UI
        "report": {
            "summary": report.summary if report else None,
            "checklist": report.checklist_coverage_json if report else None,
            "counselor_said": report.counselor_said_json if report else None,
            "missed_points": report.missed_points_json if report else None,
            "parent_signals": report.parent_buying_signals_json if report else None,
            "parent_doubts": report.parent_doubts_json if report else None,
            "parent_objections": report.parent_objections_json if report else None,
            "weak_points": report.counselor_weak_points_json if report else None,
            "improvements": report.counselor_improvements_json if report else None,
            "sales_points": report.sales_increase_points_json if report else None,
            "next_best_action": report.next_best_action_json if report else None,
            "scores": {
                "opening_score": report.opening_score,
                "opening_reason": report.opening_reason,
                "needs_discovery_score": report.needs_discovery_score,
                "needs_discovery_reason": report.needs_discovery_reason,
                "product_explanation_score": report.product_explanation_score,
                "product_explanation_reason": report.product_explanation_reason,
                "objection_handling_score": report.objection_handling_score,
                "objection_handling_reason": report.objection_handling_reason,
                "closing_score": report.closing_score,
                "closing_reason": report.closing_reason,
                "tone_and_empathy_score": report.tone_and_empathy_score,
                "tone_and_empathy_reason": report.tone_and_empathy_reason,
            } if report else None,
            "transcript_segments": report.transcript_segments if report else None,
        } if report else None,
    }