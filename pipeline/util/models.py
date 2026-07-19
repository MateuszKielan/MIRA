#============== General Information ==============
# This file defines the model classes used in the conversion
# The XML classes are used in creating the XML tree 
# The Mapping classes are used in parsing the mapping language
#===================================================


from typing import List, Dict, Optional
from abc import ABC
from dataclasses import dataclass, field


#==================================
# XML model
#==================================

class XMLBaseNode(ABC):
    """Abstract class for defining is_leaf property"""
    @property
    def is_leaf(self) -> bool:
        return False


class XMLtree:
    def __init__(self, name: str, content: Optional[list] = None):
        self.name = name
        self.content = content if content is not None else []

    def add_record(self, record):
        self.content.append(record)


class XMLrecord():
    def __init__(self, id: str, timestamp: str, content: Optional[list] = None):
        """
        Docstring for __init__
        
        :param id: id of the particular record
        :param timestamp: timestamp of creation of the particuar record
        """
        self.id = id
        self.timestamp = timestamp
        self.content = content if content is not None else []

    def add_node(self, node):
        """
        Function that receives a node and adds it to the content of the record.

        :param node: Description
        """
        self.content.append(node)


class XMLnode(XMLBaseNode):
    def __init__(self, title: str, attribs: dict, content: Optional[List] = None, path: Optional[List] = None):
        """
        Docstring for __init__
        
        :param title: Title of the particular Node (entry point)
        :param content: All the nested nodes within
        :param path: path to reach the node. This can be generate later from the content of the nodes
        """
        self.title = title
        self.attribs = attribs
        self.content = content if content is not None else []
        self.path = path if path is not None else []


class XMLnodeLeaf(XMLBaseNode):
    def __init__(self, title: str, data: str, path: Optional[List] = None):
        self.title = title
        self.data = data 
        self.path = path if path is not None else []

    @property
    def is_leaf(self) -> bool:
        return True

#==================================
# Parser model
#==================================


@dataclass
class Mapping:
    namespaces: dict[str, str] = field(default_factory=dict)
    entities: dict[str, "EntityMapping"] = field(default_factory=dict)
    rules: dict[str, "RuleMapping"] = field(default_factory=dict)
    lookup_registry: dict[str, dict] = field(default_factory=dict)


@dataclass
class EntityMapping:
    name: str
    selector: str
    source_tag: str
    link_to: str = None
    uri_template: str = None
    source_attr: Optional[str] = None
    subject_template: Optional[str] = None
    rdf_type: Optional[str] = None
    properties: list["PropertyMapping"] = field(default_factory=list)


@dataclass
class PropertyMapping:
    name: str
    selector: str
    source_tag: Optional[str] = None
    predicate: Optional[str] = None
    object_type: Optional[str] = None
    datatype: Optional[str] = None
    components: list[str] = field(default_factory=list)
    lookup: Optional[str] = None
    via: Optional[str] = None
    match_key: Optional[str] = None


#==================================
# Rule model
#==================================
# Rules infer properties / relations that are not explicitly stated in the
# source XML. A rule is either declarative (StructuredRule, with match / where /
# emit clauses) or a raw SPARQL CONSTRUCT query (SparqlRule).


@dataclass
class RuleMatchPattern:
    """One graph pattern in a structured rule's ``match`` clause.

    :param var: variable bound by this pattern (e.g. ``?p1``)
    :param type: optional rdf:type the matched subject must have
    :param properties: predicate -> object constraints the subject must satisfy
    """
    var: str
    type: Optional[str] = None
    properties: dict = field(default_factory=dict)


@dataclass
class RuleEmit:
    """One triple template emitted when a structured rule matches.

    :param s: subject (literal term or a variable from ``match``)
    :param p: predicate
    :param o: object (literal term or a variable from ``match``)
    """
    s: str
    p: str
    o: str


@dataclass
class RuleMapping:
    """Base class for inference rules.

    Concrete rules are either a :class:`StructuredRule` or a :class:`SparqlRule`.
    """
    name: str
    description: Optional[str] = None


@dataclass
class StructuredRule(RuleMapping):
    """Rule expressed declaratively with ``match`` / ``where`` / ``emit`` clauses."""
    match: list[RuleMatchPattern] = field(default_factory=list)
    where: list[dict] = field(default_factory=list)
    emit: list[RuleEmit] = field(default_factory=list)


@dataclass
class SparqlRule(RuleMapping):
    """Rule expressed as a SPARQL ``CONSTRUCT`` query (heavier to execute)."""
    sparql: str = ""
    
