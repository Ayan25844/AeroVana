from __future__ import annotations

import json
import math
from dataclasses import dataclass

from app.schemas.task import AnswerType, SceneEntity, ScoringMethod


@dataclass
class ComputedAnswer:
    canonical_answer: str
    human_readable_answer: str
    answer_type: AnswerType
    evidence_entity_ids: list[str]
    scoring_method: ScoringMethod


class ReferenceAnswerEngine:
    """Deterministically computes reference answers directly from ground-truth entities."""

    def compute_for_template(
        self,
        template_key: str,
        entities: list[SceneEntity],
        target_ids: list[str] | None = None,
    ) -> ComputedAnswer:
        by_id = {e.id: e for e in entities}

        if template_key == "count_visible_people":
            people = [
                e for e in entities
                if e.object_class == "person" and e.visibility in ("visible", "partially_visible")
            ]
            count = len(people)
            return ComputedAnswer(
                canonical_answer=str(count),
                human_readable_answer=f"{count} visible {'person' if count == 1 else 'people'}",
                answer_type="count",
                evidence_entity_ids=[p.id for p in people],
                scoring_method="exact_match",
            )

        if template_key == "count_rescue_boats":
            boats = [
                e for e in entities
                if e.object_class == "rescue_boat" and e.visibility in ("visible", "partially_visible")
            ]
            count = len(boats)
            return ComputedAnswer(
                canonical_answer=str(count),
                human_readable_answer=f"{count} rescue {'boat' if count == 1 else 'boats'}",
                answer_type="count",
                evidence_entity_ids=[b.id for b in boats],
                scoring_method="exact_match",
            )

        if template_key == "person_side_of_building":
            if not target_ids or len(target_ids) < 2:
                raise ValueError("person_side_of_building requires [person_id, building_id]")
            person = by_id[target_ids[0]]
            building = by_id[target_ids[1]]
            side = "left" if person.center.x < building.center.x else "right"
            return ComputedAnswer(
                canonical_answer=side,
                human_readable_answer=f"To the {side} of the building",
                answer_type="spatial_relation",
                evidence_entity_ids=[person.id, building.id],
                scoring_method="normalized_text",
            )

        if template_key == "person_on_rooftop":
            rooftop_people = [
                e for e in entities
                if e.object_class == "person"
                and any(r.type == "on_rooftop" for r in e.relationships)
            ]
            is_true = len(rooftop_people) > 0
            evidence = [p.id for p in rooftop_people]
            for p in rooftop_people:
                for r in p.relationships:
                    if r.type == "on_rooftop" and r.target_id not in evidence:
                        evidence.append(r.target_id)
            if not evidence:
                evidence = [e.id for e in entities if e.object_class in ("person", "building")]
            return ComputedAnswer(
                canonical_answer="true" if is_true else "false",
                human_readable_answer="Yes, a person is on a rooftop" if is_true else "No person is on a rooftop",
                answer_type="boolean",
                evidence_entity_ids=evidence,
                scoring_method="exact_match",
            )

        if template_key == "person_partially_obscured":
            obscured = [
                e for e in entities
                if e.object_class == "person" and e.occlusion in ("partial", "heavy")
            ]
            is_true = len(obscured) > 0
            evidence = [p.id for p in obscured]
            for p in obscured:
                for r in p.relationships:
                    if r.type == "partially_obscured_by" and r.target_id not in evidence:
                        evidence.append(r.target_id)
            if not evidence:
                evidence = [e.id for e in entities if e.object_class == "person"]
            return ComputedAnswer(
                canonical_answer="true" if is_true else "false",
                human_readable_answer="Yes, a visible person is partially obscured" if is_true else "No visible person is obscured",
                answer_type="boolean",
                evidence_entity_ids=evidence,
                scoring_method="exact_match",
            )

        if template_key == "road_blocked_by_debris":
            roads = [e for e in entities if e.object_class == "road_segment"]
            blocked_roads = [r for r in roads if r.attributes.get("blocked") is True]
            is_blocked = len(blocked_roads) > 0
            evidence = [r.id for r in (blocked_roads or roads)]
            for r in blocked_roads:
                for rel in r.relationships:
                    if rel.type == "blocked_by" and rel.target_id not in evidence:
                        evidence.append(rel.target_id)
            return ComputedAnswer(
                canonical_answer="true" if is_blocked else "false",
                human_readable_answer="Yes, the road segment is blocked by debris" if is_blocked else "No, the road segment is clear",
                answer_type="boolean",
                evidence_entity_ids=evidence,
                scoring_method="exact_match",
            )

        if template_key == "closest_person_side_to_boat":
            if not target_ids or len(target_ids) < 2:
                raise ValueError("closest_person_side_to_boat requires [person_id, boat_id]")
            person = by_id[target_ids[0]]
            boat = by_id[target_ids[1]]
            side = "left" if person.center.x < boat.center.x else "right"
            return ComputedAnswer(
                canonical_answer=side,
                human_readable_answer=f"To the {side} of the rescue boat",
                answer_type="spatial_relation",
                evidence_entity_ids=[person.id, boat.id],
                scoring_method="normalized_text",
            )

        if template_key == "closest_person_to_boat_id":
            people = [e for e in entities if e.object_class == "person" and e.visibility != "submerged"]
            boats = [e for e in entities if e.object_class == "rescue_boat" and e.visibility != "submerged"]
            if not people or not boats:
                raise ValueError("closest_person_to_boat_id requires at least one person and one boat")
            boat = boats[0]
            closest = min(
                people,
                key=lambda p: math.hypot(p.center.x - boat.center.x, p.center.y - boat.center.y),
            )
            return ComputedAnswer(
                canonical_answer=closest.id,
                human_readable_answer=f"{closest.id} is closest to {boat.id}",
                answer_type="categorical",
                evidence_entity_ids=[closest.id, boat.id],
                scoring_method="normalized_text",
            )

        if template_key == "rescue_boat_present":
            boats = [
                e for e in entities
                if e.object_class == "rescue_boat" and e.visibility in ("visible", "partially_visible")
            ]
            is_present = len(boats) > 0
            return ComputedAnswer(
                canonical_answer="true" if is_present else "false",
                human_readable_answer="Yes, a rescue boat is visible" if is_present else "No rescue boat is visible",
                answer_type="boolean",
                evidence_entity_ids=[b.id for b in boats],
                scoring_method="exact_match",
            )

        if template_key == "rescue_boat_occluded":
            boats = [e for e in entities if e.object_class == "rescue_boat" and e.visibility != "submerged"]
            occluded = [b for b in boats if b.occlusion in ("partial", "heavy") or b.visibility == "partially_visible"]
            is_occluded = len(occluded) > 0
            return ComputedAnswer(
                canonical_answer="true" if is_occluded else "false",
                human_readable_answer="Yes, the rescue boat is partially submerged or occluded" if is_occluded else "No, the rescue boat is unoccluded",
                answer_type="boolean",
                evidence_entity_ids=[b.id for b in (occluded or boats)],
                scoring_method="exact_match",
            )

        if template_key == "rescue_boat_visibility_level":
            boats = [e for e in entities if e.object_class == "rescue_boat"]
            if not boats:
                raise ValueError("rescue_boat_visibility_level requires at least one rescue_boat")
            boat = boats[0]
            return ComputedAnswer(
                canonical_answer=boat.visibility,
                human_readable_answer=f"Rescue boat visibility is {boat.visibility}",
                answer_type="categorical",
                evidence_entity_ids=[boat.id],
                scoring_method="normalized_text",
            )

        if template_key == "locate_rescue_boat":
            boats = [e for e in entities if e.object_class == "rescue_boat" and e.visibility != "submerged"]
            if not boats:
                raise ValueError("locate_rescue_boat requires a visible rescue_boat")
            boat = boats[0]
            nb = boat.normalized_bounding_box
            bbox_json = json.dumps(
                {"x": nb.x, "y": nb.y, "width": nb.width, "height": nb.height}
            )
            return ComputedAnswer(
                canonical_answer=bbox_json,
                human_readable_answer=f"Normalized bounding box ({nb.x}, {nb.y}, {nb.width}, {nb.height})",
                answer_type="spatial_relation",
                evidence_entity_ids=[boat.id],
                scoring_method="normalized_text",
            )

        if template_key == "count_entity_class":
            if not target_ids:
                raise ValueError("count_entity_class requires [object_class]")
            cls_name = target_ids[0]
            matches = [
                e for e in entities
                if e.object_class == cls_name
                and (e.ground_truth_verified or e.visibility != "submerged")
            ]
            count = len(matches)
            return ComputedAnswer(
                canonical_answer=str(count),
                human_readable_answer=f"{count} visible {cls_name.replace('_', ' ')}",
                answer_type="count",
                evidence_entity_ids=[m.id for m in matches],
                scoring_method="exact_match",
            )

        if template_key == "entity_class_present":
            if not target_ids:
                raise ValueError("entity_class_present requires [object_class]")
            cls_name = target_ids[0]
            matches = [
                e for e in entities
                if e.object_class == cls_name
                and (e.ground_truth_verified or e.visibility != "submerged")
            ]
            is_present = len(matches) > 0
            return ComputedAnswer(
                canonical_answer="true" if is_present else "false",
                human_readable_answer=f"Yes, {cls_name.replace('_', ' ')} visible" if is_present else f"No {cls_name.replace('_', ' ')} visible",
                answer_type="boolean",
                evidence_entity_ids=[m.id for m in matches],
                scoring_method="exact_match",
            )

        if template_key == "locate_entity":
            if not target_ids:
                raise ValueError("locate_entity requires [entity_id]")
            ent = by_id[target_ids[0]]
            nb = ent.normalized_bounding_box
            return ComputedAnswer(
                canonical_answer=json.dumps({"x": nb.x, "y": nb.y, "width": nb.width, "height": nb.height}),
                human_readable_answer=f"Normalized bounding box ({nb.x}, {nb.y}, {nb.width}, {nb.height})",
                answer_type="spatial_relation",
                evidence_entity_ids=[ent.id],
                scoring_method="normalized_text",
            )

        if template_key == "entity_occluded":
            if not target_ids:
                raise ValueError("entity_occluded requires [entity_id]")
            ent = by_id[target_ids[0]]
            is_occ = (
                ent.occlusion in ("partial", "heavy")
                or ent.visibility in ("partially_visible", "submerged")
            )
            return ComputedAnswer(
                canonical_answer="true" if is_occ else "false",
                human_readable_answer="Yes, partially occluded or submerged" if is_occ else "No, unoccluded",
                answer_type="boolean",
                evidence_entity_ids=[ent.id],
                scoring_method="exact_match",
            )

        if template_key == "entity_visibility_level":
            if not target_ids:
                raise ValueError("entity_visibility_level requires [entity_id]")
            ent = by_id[target_ids[0]]
            return ComputedAnswer(
                canonical_answer=ent.visibility,
                human_readable_answer=f"{ent.id} visibility is {ent.visibility}",
                answer_type="categorical",
                evidence_entity_ids=[ent.id],
                scoring_method="normalized_text",
            )

        if template_key == "total_rescue_targets":
            target_classes = {"human", "animal", "rescue_vessel", "rescue_vehicle", "person", "rescue_boat"}
            visible_targets = [
                e for e in entities
                if e.object_class in target_classes
                and (e.ground_truth_verified or e.visibility != "submerged")
            ]
            return ComputedAnswer(
                canonical_answer=str(len(visible_targets)),
                human_readable_answer=f"{len(visible_targets)} total visible rescue-relevant entities",
                answer_type="count",
                evidence_entity_ids=[e.id for e in visible_targets],
                scoring_method="exact_match",
            )

        raise ValueError(f"Unknown question template key: {template_key}")
