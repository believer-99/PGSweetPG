"""Conservative rejection of obvious non-accommodation name matches."""
import re

def osm_candidate_name(name):
    return not re.search(r'\broad\s*$|\bdegree college\b|\bcricket academy\b|\btea shop\b',name or '',re.I)
