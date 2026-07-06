from backend.services.sam_tournament_history import looks_like_tournament_history_query


def test_tournament_history_detector_covers_outcome_and_round_questions():
    assert looks_like_tournament_history_query("Who won the Street Fighter II tournament?")
    assert looks_like_tournament_history_query("Who beat me in the semifinals?")
    assert looks_like_tournament_history_query("Who won the finals?")
    assert not looks_like_tournament_history_query("How do I start a tournament?")
