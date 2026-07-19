#============== General Information ==============
# This file is responsible for using the parsed mapping language object for conversion.
# It consumes each XMLrecord and converts it to an RDF graph using the Mapping.
# Workflow:
#   1. Namespace binding
#   2. Find entity nodes in the XML tree
#   3. Build subject URI from template + node attributes
#   4. Resolve each property: data leaf / composite child / lookup
#   5. Return a populated rdflib Graph
#=================================================

#==============Imports==============
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional
#-----------------------------------
from rdflib import Graph, Namespace, Literal, URIRef
from rdflib.namespace import RDF
#-----------------------------------
from util.models import XMLrecord, XMLnode, XMLnodeLeaf, Mapping, EntityMapping, PropertyMapping
#===================================





# =================================================
# Namespace / URI helpers
# =================================================

def resolve_ns(value: str, namespaces: dict[str, str]) -> URIRef:
    """
    Resolve a prefixed name (e.g. 'sdo:givenName') or full IRI to a URIRef.
        - If covers the case where the value is already a full IRI

    :param value: the value of the current node. 
    :param namespaces: map of namespaces and prefixes
    """
    if value.startswith(("http://", "https://")):
        return URIRef(value)
    if ":" in value:
        prefix, local = value.split(":", 1)
        if prefix in namespaces:
            return URIRef(namespaces[prefix] + local)
    return URIRef(value)


def build_subject_uri(entity: EntityMapping, node: XMLnode, namespaces: dict[str, str]) -> URIRef:
    """
    Build the subject URI by filling the entity's URI template with node attributes.
    
    :param entity: entity mapping rules
    :param node: node in XML object (see util/models.py)
    :param namespaces: map of namespaces and prefixes
    """

    template = entity.subject_template or entity.uri_template or ""

    # Replace namespace prefix placeholders first (e.g. {base_uri})
    for prefix, uri in namespaces.items():
        template = template.replace(f"{{{prefix}}}", uri)

    # Handle {base} as a shorthand for base_uri
    if "{base}" in template and "base_uri" in namespaces:
        template = template.replace("{base}", namespaces["base_uri"])

    # Replace XML attribute placeholders (e.g. {pid})
    for attr_name, attr_val in node.attribs.items():
        template = template.replace(f"{{{attr_name}}}", attr_val)

    # For any remaining placeholders, try child leaf data (e.g. {RecordGUID} stored as a text element).
    # A2A GUIDs are wrapped in literal curly braces ({uuid}), so strip them before embedding in a URI.
    for var in re.findall(r'\{(\w+)\}', template):
        value = find_leaf_data(node, var)
        if value is not None:
            value = value.strip().strip("{}")
            template = template.replace(f"{{{var}}}", value)

    return URIRef(template)





# =================================================
# XML tree traversal
# =================================================

def find_entity_nodes(node, tag: str) -> list:
    """
    Recursively collect all non-leaf descendants whose title matches tag.
    
    :param node: current node
    :param tag: tag that we are looking through
    """
    results = []
    for child in getattr(node, "content", []):
        if child.title == tag and not child.is_leaf:
            results.append(child)
        results.extend(find_entity_nodes(child, tag))
    return results


def find_leaf_data(node, tag: str) -> Optional[str]:
    """
    Return the text of the first leaf descendant whose title matches tag.
    
    :param node: current node
    :param tag: tag that we are looking through
    """
    for child in getattr(node, "content", []):
        if child.title == tag:
            if child.is_leaf:
                return child.data
            # Non-leaf with the same tag — not a data node, skip it
            continue
        result = find_leaf_data(child, tag)
        if result is not None:
            return result
    return None





# =================================================
# Property value builders
# =================================================

def make_literal(value: str, datatype: Optional[str], namespaces: dict[str, str]) -> Literal:
    """
    Wrap a string value in an RDF Literal with an optional XSD datatype.
    
    :param value: value to be processed
    :param datatype: datatype of the value
    :param namespaces: map of prefix:namespace 
    """
    if datatype:
        return Literal(value, datatype=resolve_ns(datatype, namespaces))
    
    return Literal(value)


def format_date_components(parts: list[str]) -> Optional[str]:
    """
    Assemble [Year, Month, Day] string parts into an ISO date and validate
    against the calendar. Falls back to year-only if month/day are missing
    or the assembled date is not a real date. 
    
    Returns None if nothing usable.

    :param parts: list of three string components in [Year, Month, Day] order
    """
    if len(parts) != 3:
        return None

    year, month, day = parts

    if year and month and day:
        candidate = f"{year.zfill(4)}-{month.zfill(2)}-{day.zfill(2)}"
        try:
            datetime.strptime(candidate, "%Y-%m-%d")
            return candidate
        except ValueError:
            return None

    return year or None


def build_composite_value(entity_node: XMLnode, prop: PropertyMapping) -> Optional[str]:
    """
    Assemble a value from named sub-components of a child node.

    For dates (xsd:date) with [Year, Month, Day] components the result is
    formatted and validated as YYYY-MM-DD. Other composites are joined with a space.

    :param entity_node: XMLnode of the current entity
    :param prop: mapping for the Property
    """

    # Find the parent container (e.g. BirthDate), or fall back to the entity node itself
    parent = entity_node
    if prop.source_tag:
        candidates = find_entity_nodes(entity_node, prop.source_tag)
        if not candidates:
            return None
        parent = candidates[0]

    parts = [find_leaf_data(parent, component) or "" for component in prop.components]

    if prop.datatype and "date" in prop.datatype:
        return format_date_components(parts)

    # Take the big expression out of the return
    return " ".join(p for p in parts if p) or None


def resolve_lookup(raw_value: str, lookup_ref: str, mapping: Mapping, namespaces: dict[str, str]) -> Optional[URIRef]:
    """
    Map a raw XML value to a URI via the lookup registry.
    
    :param raw_value: value that we need to match
    :param lookup_ref: reference to the lookup where the values are matched
    :param mapping: List of mapping rules
    :param namespaces: map of prefix:namespace
    """
    key = Path(lookup_ref).stem  # "genders.yaml" → "genders"
    matched = mapping.lookup_registry.get(key, {}).get(raw_value)
    if matched is None:
        return None
    return resolve_ns(matched, namespaces)





# =================================================
# Entity conversion
# =================================================

def resolve_rdf_type_property(subject: URIRef, entity: EntityMapping, mapping: Mapping, g: Graph) -> None:
    """
    Emit rdf_type triples for entities.

    :param subject: URIRef of the entity for which we are adding the triples
    :param entity: the Mapping rule for the entity
    :param mapping: full list of mapping rules
    :param g: graph
    """
    ns = mapping.namespaces

    if entity.rdf_type:
        g.add((subject, RDF.type, resolve_ns(entity.rdf_type, ns)))


def resolve_entity_linking(subject: URIRef, entity: EntityMapping, root, mapping: Mapping, g: Graph) -> None:
    """
    Emit link_to triples for one entity instance.

    The link_to target URI is rebuilt with build_subject_uri because the target
    entity's URI was constructed from XML attributes, not a static string, so
    a plain resolve_ns would produce the unfilled template instead of the real URI.

    :param subject: URIRef of the entity for which we are adding the triples
    :param entity: the Mapping rule for the entity
    :param root: root node
    :param mapping: full list of mapping rules
    :param g: graph
    """
    ns = mapping.namespaces

    link = entity.link_to
    if not link or not isinstance(link, dict):
        return

    target_name = link.get("target")
    predicate_str = link.get("predicate")
    if not target_name or not predicate_str:
        return

    target_entity = mapping.entities.get(target_name)
    if not target_entity:
        return

    target_nodes = find_entity_nodes(root, target_entity.source_tag)
    if not target_nodes:
        return

    target_subject = build_subject_uri(target_entity, target_nodes[0], ns)
    g.add((subject, resolve_ns(predicate_str, ns), target_subject))


def handle_data_property(entity: EntityMapping, entity_node: XMLnode, root,
                         prop: PropertyMapping, mapping: Mapping,
                         ns: dict[str, str]) -> list:
    """
    Handle a 'data' selector: a leaf descendant of the entity node.

    Functions as follows:
        1. Retrieve a raw string of data from the source tag.
        2. If lookup is reference in the mappings then map the value in the lookup
        3. If lookup is not defined process it like a literal

    :param entity: entity mapping rules
    :param entity_node: XMLnode of the current entity instance
    :param root: root node of the record (unused here, kept for handler signature parity)
    :param prop: mapping for the property being handled
    :param mapping: full set of mapping rules
    :param ns: map of prefix:namespace
    """

    raw_value = find_leaf_data(entity_node, prop.source_tag)
    if not raw_value:
        return []

    if prop.lookup:
        obj = resolve_lookup(raw_value, prop.lookup, mapping, ns)
    else:
        obj = make_literal(raw_value, prop.datatype, ns)

    return [obj] if obj is not None else []


def handle_child_property(entity: EntityMapping, entity_node: XMLnode, root,
                          prop: PropertyMapping, mapping: Mapping,
                          ns: dict[str, str]) -> list:
    """
    Handle a 'child' selector: assemble a composite value from named sub-components.

    Functions as follows:
        1. Builds composite value defined in .components
        2. Processes the composite value as a Literal

    :param entity: entity mapping rules
    :param entity_node: XMLnode of the current entity instance
    :param root: root node of the record (unused here, kept for handler signature parity)
    :param prop: mapping for the property being handled
    :param mapping: full set of mapping rules (unused here, kept for handler signature parity)
    :param ns: map of prefix:namespace
    """
    if not prop.components:
        return []
    composite = build_composite_value(entity_node, prop)
    if not composite:
        return []
    return [make_literal(composite, prop.datatype, ns)]


def handle_related_property(entity: EntityMapping, entity_node: XMLnode, root,
                            prop: PropertyMapping, mapping: Mapping,
                            ns: dict[str, str]) -> list:
    """
    Handle a 'related' selector: resolve values from sibling nodes (e.g. RelationEP)
    keyed back to the entity by match_key (e.g. PersonKeyRef ↔ Person/@pid).
    """
    if not prop.via or not prop.match_key:
        return []

    entity_key = entity_node.attribs.get(entity.source_attr, "").strip().strip("{}")
    if not entity_key:
        return []

    objects = []
    for related_node in find_entity_nodes(root, prop.via):
        ref = find_leaf_data(related_node, prop.match_key)
        if ref is None or ref.strip().strip("{}") != entity_key:
            continue

        raw_value = find_leaf_data(related_node, prop.source_tag)
        if not raw_value:
            continue

        if prop.lookup:
            obj = resolve_lookup(raw_value, prop.lookup, mapping, ns)
        else:
            obj = make_literal(raw_value, prop.datatype, ns)
        if obj is not None:
            objects.append(obj)

    return objects


SELECTOR_HANDLERS = {
    "data": handle_data_property,
    "child": handle_child_property,
    "related": handle_related_property,
}


def convert_entity(root, entity: EntityMapping, mapping: Mapping, g: Graph) -> None:
    """
    Find all instances of entity under root and emit their triples into g.

    Conversion process:
        1. Extract all instances of the entity (instance = Person)
        2. For each instance:
            2.1 Build instance URI
            2.2 Add entity type (e.g PersonObservation) 
            2.3 Link with other entities (if specifically defined)
            2.4 Add properties


    :param root: root node from the XML object
    :param entity: entity mapping
    :param mapping: full set of mapping rules
    :param g: graph to mutate with the emitted triples
    """

    ns = mapping.namespaces
    entity_nodes = find_entity_nodes(root, entity.source_tag)

    for entity_node in entity_nodes:
        subject = build_subject_uri(entity, entity_node, ns)

        # Resolve rdf_type and link_to
        resolve_rdf_type_property(subject, entity, mapping, g)
        resolve_entity_linking(subject, entity, root, mapping, g)

        for prop in entity.properties:
            if not prop.predicate:
                continue

            handler = SELECTOR_HANDLERS.get(prop.selector)
            
            if handler is None:
                continue

            objects = handler(entity, entity_node, root, prop, mapping, ns)
            if not objects:
                continue

            predicate = resolve_ns(prop.predicate, ns)

            for obj in objects:
                g.add((subject, predicate, obj))





# =================================================
# Public entry point
# =================================================

def convert_single_record(record: XMLrecord, mapping: Mapping, g: Graph) -> None:
    """
    Convert one XMLrecord and merge its triples into g.

    Triples are first written to a per-record scratch graph so that a record
    raising mid-conversion does not leak partial state into g — the merge
    only happens once the record is fully built.

    :param record: a record represented in a XMLrecord model (see util/models.py)
    :param mapping: a mapping language parsed into a Mapping model (see util/models.py)
    :param g: graph to mutate with the record's triples
    """
    scratch = Graph()

    for entity in mapping.entities.values():
        for root_node in record.content:
            convert_entity(root_node, entity, mapping, scratch)

    g += scratch
