"""Exercise actual tool decorators without requiring a generated snapshot."""
import ast
from pathlib import Path
import unittest
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

NAMES = {'get_connection_status', 'get_project_manifest', 'get_project_context', 'find_project_context', 'get_live_head'}
OPEN_WORLD = {'get_live_head'}

class ToolAnnotationsTests(unittest.IsolatedAsyncioTestCase):
    async def test_registered_tools_advertise_read_only(self):
        source = Path(__file__).with_name('server.py')
        tree = ast.parse(source.read_text(encoding='utf-8'))
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in NAMES]
        self.assertEqual({node.name for node in functions}, NAMES)
        server = FastMCP('annotation-regression-test')
        namespace = {'mcp': server, 'ToolAnnotations': ToolAnnotations}
        module = ast.Module(body=functions, type_ignores=[])
        exec(compile(ast.fix_missing_locations(module), str(source), 'exec'), namespace)
        tools = await server.list_tools()
        self.assertEqual({tool.name for tool in tools}, NAMES)
        for tool in tools:
            with self.subTest(tool=tool.name):
                self.assertIsNotNone(tool.annotations)
                self.assertIs(tool.annotations.readOnlyHint, True)
                self.assertIs(tool.annotations.destructiveHint, False)
                self.assertIs(tool.annotations.idempotentHint, True)
                self.assertIs(tool.annotations.openWorldHint, tool.name in OPEN_WORLD)
        namespace['packet'] = {'commit': '0' * 40}
        status = namespace['get_connection_status']()
        self.assertIs(status['github_writes_enabled'], False)
        self.assertIs(status['automatic_chat_capture'], False)

if __name__ == '__main__':
    unittest.main()
