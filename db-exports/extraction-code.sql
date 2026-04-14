SELECT
    ss.country_code,
    ss.session_id,
    ss.resolution_title,
    ss.summary,
    ss.relevant,
    v.vote
FROM speech_summaries ss
INNER JOIN votes v
    ON ss.country_code    = v.country_code
    AND ss.session_id     = v.session_id
    AND ss.resolution_title = v.resolution_title
WHERE ss.relevant = 1;