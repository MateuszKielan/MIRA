#==============Imports=============
import typing
from termcolor import colored


#------------KG imports------------
from rdflib import Graph, Namespace, Literal, URIRef
from rdflib.namespace import RDF, RDFS, XSD

#---------Internal Module----------
from util.models import *

#---------HTML generation----------
import webbrowser
import os
#==================================

DATATYPE_MAP = {
    'xsd:string': XSD.string,
    'xsd:integer': XSD.integer,
    'xsd:decimal': XSD.decimal,
    'xsd:float': XSD.float,
    'xsd:double': XSD.double,
    'xsd:boolean': XSD.boolean,
    'xsd:date': XSD.date,
    'xsd:dateTime': XSD.dateTime,
    'xsd:time': XSD.time,
}


def display_node(node: XMLnode, depth: int) -> None:
    """
    Displaying a node (branch) until we reach leafs 
    
    :param node: current node 
    :param depth: depth of the tree. required to adjust spaces
    """
    if hasattr(node, 'content'):
        for child in node.content:
            if hasattr(child, 'content'):
                print(" "*depth + colored(f'{child.title}, | child nodes: {len(child.content)}', 'yellow'))
                display_node(child, depth = depth + 1)
            else:
                print(" "*depth + colored(f'{child.title} | {child.data}', 'blue'))            
    else:
        print(" "*depth + f'{node.title} | {node.data}')


def display_tree(tree: XMLtree) -> None:
    """
    Funciton display_tree that displays the visualizes the retrieved XML tree.

    :param tree: tree object
    """
    if tree.content:

        print(colored(f"Tree name: {tree.name}", attrs=["bold", "underline"]))
        print(colored(f"Records in tree: {len(tree.content)}", attrs=["bold", "underline"]))
        print(" ")

        if tree.content:
            record = tree.content[0]
            print(colored(f"\nRecord ID: {record.id}", attrs=["bold", "underline"]))
            print(colored(f"Timestamp: {record.timestamp}", attrs=["bold", "underline"]))
            print(" ")

            if record.content:
                node = record.content[0]
                print(f"First node: {node.title}")
                print(f"Child nodes: {len(node.content)}")

                for child in node.content:
                    print(colored(f'{child.title}, | child nodes: {len(child.content)}', 'magenta', attrs=["bold"]))
                    display_node(child, 1)
                    print(" ")


def generate_html_report(file_name, errors_by_record, hard_rule_4, total_triples, output_path="report.html"):
    """
    Generates a HTML report with a rule reference popup and error table.
    """
    RULES_DEFINITION = {
        "Hard Rules": [
            {"nr": "H1", "scope": "All", "content": "More than 5% of ages is not standardized in IISG-ListofAges"},
            {"nr": "H2", "scope": "All", "content": "More than 5% of locations is not standardized in IISG-ListOfToponyms"},
            {"nr": "H3", "scope": "All", "content": "Reported date is not in YYYY-MM-DD or DD-MM-YYYY format."},
            {"nr": "H4", "scope": "All", "content": "Multiple soft rules are broken in one record"},
            {"nr": "H5", "scope": "All", "content": "Mother is at least 13 and at most 50 years older / old when child is born."},
            {"nr": "H5", "scope": "All", "content": "Father is at least 13 years older / old when child is born."},
            {"nr": "H6", "scope": "Birth", "content": "More than 1% of fathers has a different family name than the newborn child."},
        ],
        "Soft Rules": [
            {"nr": "S1", "scope": "All", "content": "Reported age is not in IISG-ListofAges."},
            {"nr": "S1", "scope": "All", "content": "Reported age is listed as invalid in IISG-ListofAges."},
            {"nr": "S2", "scope": "All", "content": "Reported location is not in IISG-ListOfToponyms"},
            {"nr": "S2", "scope": "All", "content": "Reported location is listed as invalid in IISG-ListOfToponyms"},
            {"nr": "S2", "scope": "All", "content": "Reported location is listed as ambiguous in IISG-ListOfToponyms"},
            {"nr": "S3", "scope": "All", "content": "Reported date is not in YYYY-MM-DD format."},
            {"nr": "S4", "scope": "Birth", "content": "Father has a different family name than the newborn child."}
        ],
        "Extension Rules": [
            {"nr": "E1", "scope": "All", "content": "Every person should have 1 birth date."},
            {"nr": "E2", "scope": "All", "content": "Every person should have 1 birth place. "},
            {"nr": "E3", "scope": "All", "content": "Reported date is either in YYYY-MM-DD format or has a xsd:date datatype"},
            {"nr": "E4", "scope": "All", "content": "Every record should contain 1 primary source"}
        ],
        "Burger Linker Compatibility Rules": [
            {"nr": "C1", "scope": "All", "content": "Reported date is either in YYYY-MM-DD format (ISO 8601)"},
            {"nr": "C2", "scope": "All", "content": "Gender is an IRI rather than a Literal value. (I suggest sdo:Male, sdo:Female)"}
        ]
    }

    total_violations = sum(len(msgs) for msgs in errors_by_record.values())
    hr4_passed, hr4_message = hard_rule_4
    hr4_class = "pass" if hr4_passed else "fail"

    # Generate Rule Tables HTML for the Popup
    rules_html = ""
    for category, rules in RULES_DEFINITION.items():
        rules_html += f"<h3>{category}</h3><table><thead><tr><th>Rule NR</th><th>Scope</th><th>Content</th></tr></thead><tbody>"
        for r in rules:
            rules_html += f"<tr><td>{r['nr']}</td><td>{r['scope']}</td><td>{r['content']}</td></tr>"
        rules_html += "</tbody></table>"

    # CSS with Modal Styling
    style = """
    <style>
        body { font-family: 'Segoe UI', sans-serif; margin: 30px; background-color: #f4f7f6; }
        .container { max-width: 1100px; margin: auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
        .summary-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }
        .summary { display: flex; gap: 15px; margin-bottom: 30px; }
        .card { flex: 1; padding: 15px; border-radius: 6px; border: 1px solid #ddd; text-align: center; }
        .card.pass { border-left: 5px solid #28a745; }
        .card.fail { border-left: 5px solid #dc3545; }
        
        /* Modal Styles */
        .modal { display: none; position: fixed; z-index: 1000; left: 0; top: 0; width: 100%; height: 100%; background-color: rgba(0,0,0,0.6); overflow-y: auto; }
        .modal-content { background-color: #fefefe; margin: 5% auto; padding: 30px; border-radius: 10px; width: 80%; max-width: 900px; position: relative; }
        .close { position: absolute; right: 20px; top: 15px; font-size: 28px; font-weight: bold; cursor: pointer; color: #aaa; }
        .close:hover { color: #000; }
        
        /* Table Styles */
        table { width: 100%; border-collapse: collapse; margin-top: 10px; margin-bottom: 30px; font-size: 0.9em; }
        th { background: #007bff; color: white; padding: 12px; text-align: left; }
        td { padding: 12px; border-bottom: 1px solid #eee; vertical-align: top; }
        tr:nth-child(even) { background: #fafafa; }
        .btn-rule { background: #6c757d; color: white; border: none; padding: 10px 20px; border-radius: 5px; cursor: pointer; font-weight: bold; }
        .btn-rule:hover { background: #5a6268; }
    </style>
    """

    # Build Main HTML
    table_rows = ""
    for record, messages in errors_by_record.items():
        msg_items = "".join([f"<li>{msg}</li>" for msg in messages])
        table_rows += f"<tr><td><code style='font-size:0.85em'>{record}</code></td><td><ul style='margin:0; padding-left:15px; color:#d9534f;'>{msg_items}</ul></td></tr>"

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head><title>Validation Report</title>{style}</head>
    <body>
        <div class="container">
            <div class="summary-header">
                <h1>Report: {file_name}</h1>
                <button class="btn-rule" onclick="document.getElementById('ruleModal').style.display='block'">View Rule Reference</button>
            </div>
            
            <div class="summary">
                <div class="card"><strong>Triples</strong><br><span>{total_triples:,}</span></div>
                <div class="card"><strong>Records with Errors</strong><br><span>{len(errors_by_record)}</span></div>
                <div class="card {hr4_class}"><strong>Hard Rule 4</strong><br><span>{hr4_message}</span></div>
            </div>

            <h2>Violation Details</h2>
            <table>
                <thead><tr><th>Record IRI</th><th>Found Violations</th></tr></thead>
                <tbody>{table_rows if table_rows else "<tr><td colspan='2'>No violations found.</td></tr>"}</tbody>
            </table>
        </div>

        <div id="ruleModal" class="modal">
            <div class="modal-content">
                <span class="close" onclick="document.getElementById('ruleModal').style.display='none'">&times;</span>
                <h2 style="border-bottom: 2px solid #007bff; padding-bottom: 10px;">Validation Rule Reference</h2>
                {rules_html}
                <button class="btn-rule" style="width: 100%;" onclick="document.getElementById('ruleModal').style.display='none'">Close</button>
            </div>
        </div>

        <script>
            // Close modal when clicking outside of the box
            window.onclick = function(event) {{
                let modal = document.getElementById('ruleModal');
                if (event.target == modal) {{ modal.style.display = "none"; }}
            }}
        </script>
    </body>
    </html>
    """

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    
    import webbrowser, os
    webbrowser.open('file://' + os.path.abspath(output_path))