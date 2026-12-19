from apex.execution.registry import ToolRegistry


class ToolAdapter:

    def __init__(self, registry: ToolRegistry):
        self.registry = registry

    def definitions(self):
        return self.registry.definitions()

    async def execute_calls(self, tool_calls):
        results = []

        for call in tool_calls:
            result = await self.registry.execute(
                call.name,
                call.arguments,
            )

            results.append({
                "tool_call_id": call.id,
                "name": call.name,
                "result": result,
            })

        return results
