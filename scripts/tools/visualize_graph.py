"""
Graph Visualization Interface
==============================
Interactive visualization of the legal knowledge graph.
Supports both PyVis (HTML) and Streamlit interfaces.
"""

import sys
import os
import argparse
from pathlib import Path
from typing import Optional

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import networkx as nx
from pyvis.network import Network
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def load_graphml(graphml_path: Path) -> nx.Graph:
    """Load graph from GraphML file"""
    logger.info(f"Loading graph from: {graphml_path}")
    
    if not graphml_path.exists():
        raise FileNotFoundError(f"GraphML file not found: {graphml_path}")
    
    graph = nx.read_graphml(str(graphml_path))
    logger.info(f"Loaded graph with {graph.number_of_nodes()} nodes and {graph.number_of_edges()} edges")
    
    return graph


def visualize_with_pyvis(
    graph: nx.Graph,
    output_path: Path,
    height: str = "900px",
    width: str = "100%",
    filter_by_type: Optional[list] = None
):
    """
    Create interactive HTML visualization using PyVis.
    
    Args:
        graph: NetworkX graph
        output_path: Path to save HTML file
        height: Height of visualization
        width: Width of visualization
        filter_by_type: Optional list of node types to display
    """
    logger.info("Creating PyVis visualization...")
    
    # Initialize PyVis network
    net = Network(
        height=height,
        width=width,
        bgcolor="#ffffff",
        font_color="black",
        notebook=False,
        directed=graph.is_directed()
    )
    
    # Configure physics
    net.set_options("""
    {
      "physics": {
        "enabled": true,
        "stabilization": {
          "enabled": true,
          "iterations": 100
        },
        "barnesHut": {
          "gravitationalConstant": -8000,
          "centralGravity": 0.3,
          "springLength": 200,
          "springConstant": 0.04,
          "damping": 0.09
        }
      },
      "interaction": {
        "hover": true,
        "tooltipDelay": 100,
        "zoomView": true
      }
    }
    """)
    
    # Color mapping for node types
    color_map = {
        "VAN_BAN": "#FF6B6B",           # Red - Documents
        "CHUONG": "#4ECDC4",            # Teal - Chapters
        "DIEU_LUAT": "#45B7D1",         # Blue - Articles
        "CA_NHAN": "#96CEB4",           # Green - Person
        "TO_CHUC": "#FFEAA7",           # Yellow - Organization
        "CO_QUAN_NHA_NUOC": "#DDA0DD",  # Purple - State Agency
        "HANH_VI_VI_PHAM": "#FF7675",   # Light Red - Violation
        "HINH_PHAT": "#E17055",         # Orange - Punishment
        "QUYEN": "#74B9FF",             # Light Blue - Right
        "NGHIA_VU": "#A29BFE",          # Lavender - Obligation
        "TAI_SAN": "#FD79A8",           # Pink - Property
        "LINH_VUC": "#FDCB6E",          # Gold - Domain
    }
    
    # Add nodes
    node_count = 0
    for node_id, node_data in graph.nodes(data=True):
        node_type = node_data.get('node_type', 'UNKNOWN')
        
        # Filter by type if specified
        if filter_by_type and node_type not in filter_by_type:
            continue
        
        node_name = node_data.get('name', node_id)
        description = node_data.get('description', '')
        
        # Build tooltip
        tooltip = f"<b>{node_name}</b><br>"
        tooltip += f"Type: {node_type}<br>"
        if description:
            tooltip += f"Description: {description[:200]}..."
        
        # Get color
        color = color_map.get(node_type, "#CCCCCC")
        
        # Size based on node type
        size = 25 if node_type in ["VAN_BAN", "DIEU_LUAT"] else 15
        
        net.add_node(
            node_id,
            label=node_name[:30],  # Truncate long labels
            title=tooltip,
            color=color,
            size=size,
            font={'size': 12}
        )
        node_count += 1
    
    # Add edges
    edge_count = 0
    for source, target, edge_data in graph.edges(data=True):
        # Skip if nodes were filtered out
        if source not in net.get_nodes() or target not in net.get_nodes():
            continue
        
        edge_type = edge_data.get('edge_type', '')
        description = edge_data.get('description', '')
        weight = float(edge_data.get('weight', 1.0))
        
        # Build tooltip
        tooltip = f"<b>{edge_type}</b><br>"
        if description:
            tooltip += f"{description[:200]}..."
        
        # Edge width based on weight
        width = max(1, min(5, weight))
        
        net.add_edge(
            source,
            target,
            title=tooltip,
            width=width,
            arrows={'to': {'enabled': True, 'scaleFactor': 0.5}}
        )
        edge_count += 1
    
    logger.info(f"Added {node_count} nodes and {edge_count} edges to visualization")
    
    # Add legend
    legend_html = """
    <div style="position: fixed; top: 10px; right: 10px; background: white; padding: 15px; 
                border: 2px solid #ccc; border-radius: 5px; z-index: 1000;">
        <h3 style="margin-top: 0;">Node Types</h3>
        <div style="display: flex; flex-direction: column; gap: 5px;">
    """
    
    for node_type, color in color_map.items():
        legend_html += f"""
            <div style="display: flex; align-items: center; gap: 10px;">
                <div style="width: 20px; height: 20px; background: {color}; border-radius: 50%;"></div>
                <span>{node_type}</span>
            </div>
        """
    
    legend_html += """
        </div>
    </div>
    """
    
    # Save to HTML
    output_path.parent.mkdir(parents=True, exist_ok=True)
    net.save_graph(str(output_path))
    
    # Add legend to HTML file
    with open(output_path, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    html_content = html_content.replace('</body>', f'{legend_html}</body>')
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    
    logger.info(f"Visualization saved to: {output_path}")
    
    return output_path


def main():
    """Main execution function"""
    parser = argparse.ArgumentParser(
        description="Visualize Legal Knowledge Graph",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python visualize_graph.py                    # Visualize all nodes
  python visualize_graph.py --filter CA_NHAN TO_CHUC  # Filter by entity types
  python visualize_graph.py --output my_graph.html     # Custom output file
        """
    )
    
    parser.add_argument(
        "--graphml",
        type=str,
        default=None,
        help="Path to GraphML file (default: latest in outputs/)"
    )
    
    parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="Output HTML file path (default: outputs/graph_visualization.html)"
    )
    
    parser.add_argument(
        "--filter",
        nargs="+",
        default=None,
        help="Filter by node types (e.g., CA_NHAN TO_CHUC)"
    )
    
    parser.add_argument(
        "--height",
        type=str,
        default="900px",
        help="Visualization height (default: 900px)"
    )
    
    parser.add_argument(
        "--width",
        type=str,
        default="100%",
        help="Visualization width (default: 100%%)"
    )
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("Legal Knowledge Graph Visualization")
    print("=" * 60)
    
    try:
        # Find GraphML file
        if args.graphml:
            graphml_path = Path(args.graphml)
        else:
            output_dir = Path(__file__).parent.parent / "outputs"
            graphml_files = list(output_dir.glob("*.graphml"))
            
            if not graphml_files:
                print(f"\n❌ No GraphML files found in {output_dir}")
                print("\nPlease run the extraction pipeline first:")
                print("python main.py --limit 3")
                return
            
            graphml_path = sorted(graphml_files)[-1]
        
        print(f"\nUsing GraphML file: {graphml_path.name}")
        
        # Determine output path
        if args.output:
            output_path = Path(args.output)
        else:
            output_path = Path(__file__).parent.parent / "outputs" / "graph_visualization.html"
        
        # Load graph
        print("\n[1/2] Loading graph...")
        graph = load_graphml(graphml_path)
        
        # Create visualization
        print("\n[2/2] Creating visualization...")
        result_path = visualize_with_pyvis(
            graph,
            output_path,
            height=args.height,
            width=args.width,
            filter_by_type=args.filter
        )
        
        # Success message
        print("\n" + "=" * 60)
        print("Visualization Complete!")
        print("=" * 60)
        print(f"✓ Output file: {result_path}")
        print(f"\nOpen in browser:")
        print(f"  file:///{result_path.absolute()}")
        
        # Try to open in browser
        try:
            import webbrowser
            webbrowser.open(f"file:///{result_path.absolute()}")
            print("\n✓ Opened in default browser")
        except Exception as e:
            logger.debug(f"Could not auto-open browser: {e}")
        
    except Exception as e:
        logger.error(f"Error during visualization: {e}", exc_info=True)
        print(f"\n❌ Error: {e}")
        return


if __name__ == "__main__":
    main()
