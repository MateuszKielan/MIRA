#============== General Information ==============
# This file is responsible for parsing the mappings language and 
# creating objects from the mapping rules defined by user.
# The mappings are parsed into the python objects defined in models.py

# The parser is divided into 4 sections
#   1. Parsing Namespaces
#   2. Parsing Entities 
#   3. Parsing Rules 
#   4. Parsing Lookups

# The parser is order-agnostic. However, there are a number of reserved keywords
# Defined in the Global Variables section.
#=================================================


#==============Imports==============
#-------------Sys Imports-----------
import os
import sys
from pathlib import Path
#-----------------------------------
import yaml
from util.models import *
#-----------------------------------
from typing import Any
#===================================

#===================================
# Global Variables
#===================================

RESERVED_KEYS = {"namespaces", "entities", "rules", "lookups"}

WARNINGS = []
ERRORS = []


class Loader:
    """
    The Loader class is resonsible for loading the mapping file and extracting the raw 
    language. It is also used to process specific modules and return raw mappings. 
    """

    def resolve_relative_path(self, base_path: str | Path, rel_path: str | Path) -> Path:
        base_path = Path(base_path).resolve()
        return (base_path.parent / rel_path).resolve()


    def load_yaml_file(self, path: str | Path) -> dict[str, Any]:
        """
        Load a YAML file and return its parsed content.

        :param path: path to the YAML file
        :return mapping_content: parsed YAML content
        """
        path = Path(path)

        if not path.exists():
            raise FileNotFoundError(f"YAML file not found: {path}")

        with path.open("r", encoding="utf-8") as file:
            mapping_content = yaml.safe_load(file)

        if mapping_content is None:
            raise ValueError(f"The mapping file is empty: {path}")

        return mapping_content
    

    def process_module(self, mapping: str | dict | list, base_path: str | Path) -> dict | list:
        """
        Check if the mapping section is pointing to another file or
        if it is defined inline.

        :param mapping: the retrieved mapping for the section in question
        Supported forms:
            - str  -> treated as a path to another YAML file
            - dict -> inline mapping
        :param base_path: path to the main mapping file
        :return: resolved section
        """
        if mapping is None:
            raise ValueError("A mapping section is empty")

        if isinstance(mapping, str):
            base_path = Path(base_path).resolve()
            module_path = (base_path.parent / mapping).resolve()
            return self.load_yaml_file(module_path)

        if isinstance(mapping, (dict, list)):
            return mapping

        raise TypeError(
            f"Expected section to be either a file path, dict, or list, "
            f"got {type(mapping).__name__}"
        )


    def load_optional_module(self, mapping: str | dict | list | None, base_path: str | Path) -> dict | list:
        """
        Resolve a mapping section that may be omitted (left blank) by the user.
        Returns an empty dict when the section is absent, otherwise behaves like
        :meth:`process_module`.
        """
        if mapping is None:
            return {}
        return self.process_module(mapping, base_path)


    def load_raw_mappings(self, mappings_path: str | Path) -> dict:
        """
        This function loads the language provided when running the script.

        :param mappings_path: path to the main yaml file.
        :return mapping_file: file containing mappings.
        """
        mapping_file = self.load_yaml_file(mappings_path)

        # Extract the parts of the language and check for possible modules.
        # `rules` and `lookups` are optional and may be left blank.
        namespaces = self.process_module(mapping_file.get("namespaces"), mappings_path)
        entities = self.process_module(mapping_file.get("entities"), mappings_path)
        rules = self.load_optional_module(mapping_file.get("rules"), mappings_path)
        lookups = self.load_optional_module(mapping_file.get("lookups"), mappings_path)


        return {
            "namespaces": namespaces,
            "entities": entities,
            "rules": rules,
            "lookups": lookups
        }



class Parser:
    """
    The Parser class is responsible for matching the mapping language with the dataclasses: Mapping, EntityMapping, PropertyMapping.
    The output format is ready to be used in the conversion pipeline.
    """

    def __init__(self, loader: Loader):
        self.loader = loader

    def process_modular_lookups(self,lookups: set[str], base_path: str | Path) -> dict[str, dict[str,str]]:
        """
        This function extracts the lookup values from the lookup files
        """
        lookup_registry = {}
        
        for lookup in lookups:
            lookup_path = self.loader.resolve_relative_path(base_path, lookup)
            raw_lookup = self.loader.load_yaml_file(lookup_path)
            lookup_registry[Path(lookup).stem] = self.format_lookup(raw_lookup)

        return lookup_registry


    def format_lookup(self, raw_lookup: list[dict]) -> dict[str, str]:
        """
        :param raw_lookup: raw lookup list

        Convert lookup list syntax into a dictionary:
        [
            {"target": "Man", "match": "sdo:Male"},
            {"target": "Vrouw", "match": "sdo:Female"}
        ]
        ->
        {
            "Man": "sdo:Male",
            "Vrouw": "sdo:Female"
        }
        """
        formatted_lookup = {}

        for entry in raw_lookup:
            if not isinstance(entry, dict):
                raise TypeError("Each lookup entry must be a dictionary")

            if "target" not in entry or "match" not in entry:
                raise ValueError("Each lookup entry must contain 'target' and 'match'")

            target = entry["target"]
            match = entry["match"]

            formatted_lookup[target] = match

        return formatted_lookup


    def retrieve_modular_lookups(self, entities: dict[str, EntityMapping], base_path: str | Path) -> dict[str, dict[str, str]]:
        """
        Retrieve all lookup files referenced in parsed entity properties.

        :param entities: Mapping rules for the entities
        :param base_path: base path of the working directory
        """
        lookups: set[str] = set()

        for entity in entities.values():
            for prop in entity.properties:
                if prop.lookup and isinstance(prop.lookup, str) and prop.lookup.endswith((".yaml", ".yml")):
                    lookups.add(prop.lookup)

        return self.process_modular_lookups(lookups, base_path)
        

    def parse_lookups(self, raw_mappings: dict, in_line_lookups: dict, entities, base_path: str | Path) -> dict[str, dict]:
        """
        This function parses the lookup values created by the users.
        The lookup values are stored as a part of main Mapping dataclass.
        Lookups don't have a reserved keyword (See top of the file) and 
        therefore, can parsed keyword-agnostic. 

        :param raw_mappngs: the raw mappings dict
        :return lookup_registry: the dictionary of all the lookup values used in the mapping
        """
        lookup_registry = {}

        # Modular file lookups
        modular_lookups = self.retrieve_modular_lookups(entities, base_path) 
        in_line_lookups_processed = {
            key: self.format_lookup(value)
            for key, value in in_line_lookups.items()
        }

        # Inline Lookups
        for key, value in in_line_lookups_processed.items():
            if not isinstance(value, dict):
                raise TypeError(
                    f"Lookup is writtent incorrectly. Make sure it contains the target: and match: for correct mapping"
                )
            
            lookup_registry[key] = value

        return lookup_registry | modular_lookups


    def parse_property(self, property_name: str, property_attr: dict) -> PropertyMapping:
        """
        This function processes the property and its attributes

        :param property_name: name of the property retrieved from the dictionary
        :param property_attr: the property attributes
        """
        return PropertyMapping(
            name=property_name,
            **property_attr
        )


    def parse_entity(self, entity_name: str, entity_value: dict) -> EntityMapping:
        """
        This function parses raw entities into python EntityMapping object.
        It further nestedly calls parse_property on the list of properties in the config. 

        :param entity_name: name of the entity
        :param entity_value: entity mappings
        """

        # Parse entity properties
        raw_properties = entity_value.get("properties", {})
        parsed_properties = [
            self.parse_property(property_name, property_value)
            for property_name, property_value in raw_properties.items()
        ]

        # Delete properties from entity values to avoid parsing twice
        entity_data = dict(entity_value)
        entity_data.pop("properties", None)

        return EntityMapping(
            name=entity_name,
            properties=parsed_properties,
            **entity_data
        )

    # Here we parse the rules.

    def parse_match_pattern(self, raw_pattern: dict) -> RuleMatchPattern:
        """
        Parse a single graph pattern from a structured rule's ``match`` clause.

        :param raw_pattern: dict with a mandatory ``var`` and optional
            ``type`` / ``properties`` keys.
        """

        if not isinstance(raw_pattern, dict):
            raise TypeError("Each entry in a rule 'match' clause must be a dictionary")
        if "var" not in raw_pattern:
            raise ValueError("Each 'match' pattern must define a 'var'")

        return RuleMatchPattern(
            var=raw_pattern["var"],
            type=raw_pattern.get("type"),
            properties=raw_pattern.get("properties", {}) or {},
        )


    def parse_emit_triple(self, raw_triple: dict) -> RuleEmit:
        """
        Parse a single triple template from a structured rule's ``emit`` clause.

        :param raw_triple: dict with ``s``, ``p`` and ``o`` keys.
        """

        if not isinstance(raw_triple, dict):
            raise TypeError("Each entry in a rule 'emit' clause must be a dictionary")
        missing = {"s", "p", "o"} - raw_triple.keys()
        if missing:
            raise ValueError(f"An 'emit' triple is missing keys: {sorted(missing)}")

        return RuleEmit(s=raw_triple["s"], p=raw_triple["p"], o=raw_triple["o"])

    def parse_sparql_rule(self, rule_name: str, description: str, rule_value: dict) -> SparqlRule:
        """
        Parse a single sparql rule into the dataclass SparqlRule

        :param rule_name: name of the rule 
        :param rule_value: sparql query represented as the string
        """
        sparql = rule_value["sparql"]
        if not isinstance(sparql, str) or not sparql.strip():
            raise ValueError(f"Rule '{rule_name}' has an empty 'sparql' query")
        return SparqlRule(name=rule_name, description=description, sparql=sparql)


    def parse_rule(self, rule_name: str, rule_value: dict) -> RuleMapping:
        """
        Parse a single rule into a :class:`RuleMapping`.

        A rule is one of two forms:
          * SPARQL form  - carries a ``sparql`` CONSTRUCT query string.
          * Structured form - carries declarative ``match`` / ``where`` / ``emit``
            clauses.

        :param rule_name: arbitrary rule name (the dict key in the ``rules`` block)
        :param rule_value: the rule body
        """

        if not isinstance(rule_value, dict):
            raise TypeError(f"Rule '{rule_name}' must be a mapping, got {type(rule_value).__name__}")

        description = rule_value.get("description")

        # SPARQL form takes precedence: a `sparql` key unambiguously selects it.
        if "sparql" in rule_value:
            return self.parse_sparql_rule(rule_name, description, rule_value)
        
        # Parse the structured rule form
        raw_match = rule_value.get("match", [])
        raw_emit = rule_value.get("emit", [])
        if not raw_match and not raw_emit:
            raise ValueError(
                f"Rule '{rule_name}' must define either a 'sparql' query or "
                f"'match'/'emit' clauses"
            )

        return StructuredRule(
            name=rule_name,
            description=description,
            match=[self.parse_match_pattern(pattern) for pattern in raw_match],
            where=list(rule_value.get("where", []) or []),
            emit=[self.parse_emit_triple(triple) for triple in raw_emit],
        )


    def parse_rules(self, raw_rules: dict | None) -> dict[str, RuleMapping]:
        """
        Parse the ``rules`` section into a registry of :class:`RuleMapping`.

        :param raw_rules: the raw ``rules`` block (may be empty/absent)
        :return: mapping of rule name -> RuleMapping
        """

        if not raw_rules:
            return {}

        if not isinstance(raw_rules, dict):
            raise TypeError(
                f"The 'rules' section must be a mapping of rule names to rule "
                f"bodies, got {type(raw_rules).__name__}"
            )

        # Here we return the rule_name : RuleMapping
        return {
            rule_name: self.parse_rule(rule_name, rule_value)
            for rule_name, rule_value in raw_rules.items()
        }


    def parse_mapping(self,raw_mappings: dict, mapping_path: str) -> Mapping:
        """
        This function converts the raw_mappings to the dataclasses.
            raw dict -> Mapping dataclass
        It connects namespaces, entities and rules into one object later
        used in converting XML to PiCo.

        :param raw_mappings: raw diciton with loaded mappings
        """
        raw_entities = raw_mappings.get('entities')
        raw_rules = raw_mappings.get('rules')
        in_line_lookups = raw_mappings.get('lookups')

        entities = {
            entity_name: self.parse_entity(entity_name, entity_value)
            for entity_name, entity_value in raw_entities.items()
            }

        rules = self.parse_rules(raw_rules)
        lookups = self.parse_lookups(raw_mappings, in_line_lookups,  entities, mapping_path)

        parsed_mapping = Mapping(
            namespaces = raw_mappings.get('namespaces'),
            entities = entities,
            rules = rules,
            lookup_registry=lookups
        )

        return parsed_mapping


def load_mapping(path: str | Path) -> Mapping:
    """
    This function connects Loader and a Parser togeather. 
    Receives the mapping fiels path and returns the mapping objects.

    All additional mapping files are resolved from the same folder as the main mapping file provided.

    :param path: path to the main mapping file
    :return mappings: set of parsed mappings. Those include:
        1. Namespaces
        2. Entities |> properties 
        3. Rules
        4. Lookups
    """
    loader = Loader()
    parser = Parser(loader)

    raw = loader.load_raw_mappings(path)
    return parser.parse_mapping(raw, path)


if __name__ == "__main__":
    # Testing 
    mapping_path = "config/test_language/new_mappings.yaml"
    mapping_final = load_mapping(mapping_path)

    print(mapping_final)

