

#MAIN GOAL: Pipeline
#A2A -> | -> A2A -> PiCo -> dissambiguation -> burgerlinker 
# + Need instruction like way to document it. 


#==============Imports=============
#--------Logging/Documentation---------
import logging
import typing
import inspect

#-----Endpoint Requests/Processing------
from pathlib import Path
import os
import requests
import yaml
import xml.etree.ElementTree as ET 
from xml.etree.ElementTree import QName

#-------------KG imports-------------
import oxrdflib
from rdflib import Graph, Namespace, Literal, URIRef
from rdflib.namespace import RDF, RDFS

#----------Internal Modules-------------
from util.models import *
from util.utils import *
from convert import *
#==================================



#==================================
# Logger configuration 
#==================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        #logging.FileHandler('main.log'),
        #logging.StreamHandler() 
    ]
)

logger = logging.getLogger(__name__)


#==================================
# Loading data model
#==================================

CORE_DIR = Path(__file__).resolve().parent

def load_config(file_path):
    full_path = CORE_DIR / file_path
    with open(full_path, 'r') as f:
        return yaml.safe_load(f)

# CHANGE THESE TO THE CORRECT CONFIGS LATER


# HERE BUILD PYTHON OBJECTS FOR THE LANGUAGE
PROPERTY_MAPPINGS = None




#==================================
# Setting up cache retrieval 
#==================================

class Cache():
    def __init__(self, content):
        """
        This class is supposed to mimick the original request so that we don't have to make an api call every time. Just Retrieve from 
        cached file. 

        :param content: text content of the request
        """
        self.content = content.encode('utf-8')
        self.text = content
        self.status_code = 200 


#==================================
# Endpoint querying and processing
#==================================
def list_data_sets(base_url: str) -> dict:
    """
    Function list_data_sets that retrieves all the available sets of data from the archive.

    This is useful to fully automate the conversion process 

    :param base_url: base endpoint

    :return result: dictionary of sets with teiry key and setName
    """
    result = {}

    verb = "ListSets"

    params_set = {
        'verb': verb,
    }

    response = requests.get(base_url, params=params_set)
    root = ET.fromstring(response.content)

    ns = {'oai': 'http://www.openarchives.org/OAI/2.0/'}

    list_sets = root.find('oai:ListSets', ns)

    sets = list_sets.findall('oai:set', ns)

    for set in sets:
        tmp = []
        for child in set:
            tmp.append(child.text)
        result[tmp[0]] = tmp[1]

    return result
    #return None


def query_endpoint(session, base_url: str, params: dict, save: bool = True, cache: bool = False, file_path: str = 'Datasets/test_data.xml') -> requests.Response:
    """
    Function query_endpoint that queries given enpoint and returns results.
    
    This is raw endpoint with all the records.

    :param base_url: base enpdoint url
    :param params: parameters of the request see - https://webservices.memorix.nl/a2a/069eee87-2ebf-49f2-99be-5301fccdaa66?verb=ListRecords&metadataPrefix=a2a
    :param save: boolean indicating whether the file will be saved or not
    :param cache: boolean indicating wheter we retrieve from cache or not (for testing)

    :return response: response of the request
    """

    # This loads the saved file
    if (cache):
        if (os.path.exists(file_path)): 

            logger.info("Loading file from cache")

            with open(file_path, 'r', encoding='utf-8') as f:
                cached_content = f.read()

            return Cache(cached_content)


    logger.info(f"Starting a request to: {base_url}")
    logger.info(f"Request Parameters: {params}")

    response = session.get(base_url, params=params)

    logger.info(f'Request Finished status code" {response.status_code}')

    if (response.status_code == 200):

        # Write the response content into file 
        if (save):

            if (not os.path.isdir(file_path)): directory = os.path.dirname(file_path); os.makedirs(directory, exist_ok=True)

            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(response.text)

        return response
    else:
        return []


def extract_records(response: requests.Response) -> list:
    """
    Function process_response that processes the retrieved records.
    
    :param response: Request response from API endpoint

    :return records: list of records
    """
    root = ET.fromstring(response.content)

    ns = {'oai': 'http://www.openarchives.org/OAI/2.0/'}

    # Follow the xml structure every record has 
    list_records = root.find('oai:ListRecords', ns)
    records = list_records.findall('oai:record', ns)
    resumption_token = ""

    try:
        resumption_token = list_records.find('oai:resumptionToken', ns).text
    except:
        pass

    if (records is not None):
        return records, ns, resumption_token
    else:
        return []




#==================================
# Helper functions
#==================================
def get_element_attributes(element: str) -> tuple[str, dict]:
    tag = element.tag.split("}")[-1] if '}' in element.tag else element.tag
    attr = dict(element.attrib)

    return tag, attr


def get_element_data(element: str) -> str:

    if element is None:
        return ''
    if element.text is None:
        return ''
    
    return element.text.strip()






#==================================
# Building a tree
#==================================

def build_node_recursive(element: str, path: str) -> XMLnode | XMLnodeLeaf:
    """
    Function that recursively builds XMLnode with its children
    
    :param element: current node that is being processed 
    :param path: current path that the algorithm has traveled

    :return current_element: the processed element that has been converted to either
        XMLnode or XMLnodeLeaf
    """
    tag, attributes = get_element_attributes(element)

    children = list(element)

    if len(children) > 0: 
        current_element = XMLnode(tag, attributes, path=path.copy())
        for child in children:
            child_node = build_node_recursive(child, path + [current_element])
            current_element.content.append(child_node)

        return current_element
    else:
        data = get_element_data(element)
        current_element = XMLnodeLeaf(tag, data, path=path.copy())

        return current_element


def build_tree(records: List, set: str) -> XMLtree:
    """
    This function iterates through the whole XML and builds a custom tree.
    
    :param records: list of all the records
    :param set: name of the set 
    """
    tree = XMLtree(name=set)

    ns = {'oai': 'http://www.openarchives.org/OAI/2.0/'}

    for record in records:

        # record(header(identifier, datestamp))
        id = record.find('oai:header', ns).find("oai:identifier", ns).text
        datestamp = record.find('oai:header', ns).find("oai:datestamp", ns).text

        # Create the record object
        r = XMLrecord(id, datestamp)

        metadata = record.find('oai:metadata', ns)
        
        for child in metadata:
            node = build_node_recursive(child, path=[])
            r.add_node(node)

        # Add the record of the tree
        tree.add_record(r)
    return tree


#==================================
# Initializing PiCo conversion
#==================================


def convert_to_pico(xml_tree: XMLtree, set_name: str, mappings: Mapping) -> Graph:
    """
    Function convert_to_pico that takes the xml_tree created before and builds a ttl file in
    pico format

    :param xml_tree: xml tree scanned from the a2a endpoint
    """
    records = xml_tree.content
    batch_graph = Graph(store="Oxigraph")

    for prefix, uri in mappings.namespaces.items():
        if prefix != "base_uri":
            batch_graph.bind(prefix, Namespace(uri))

    for record in records:
        try:
            convert_single_record(record, mappings, batch_graph)
        except Exception as e:
            print(f"Error{e}")

    return batch_graph
    
