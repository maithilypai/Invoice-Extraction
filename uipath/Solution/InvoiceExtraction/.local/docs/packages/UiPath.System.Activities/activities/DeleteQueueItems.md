# Delete Queue Items

`UiPath.Core.Activities.DeleteQueueItems`

Deletes items from a specified queue. On Automation Cloud, items in any status except Deleted can be deleted. Standalone Orchestrator, up to and including 2026.10, also skips In Progress items without an error.

**Package:** `UiPath.System.Activities`
**Category:** Queues

## Properties

### Configuration

| Name | Display Name | Type | Default | Description |
|------|-------------|------|---------|-------------|
| `QueueItems` | Queue items | `InArgument<IEnumerable<QueueItem>>` | — | The collection of queue items to delete. On Automation Cloud, they can be in any status except **Deleted**. Standalone Orchestrator, up to and including 2026.10, also skips **In Progress** items without an error. |

## XAML Example

```xml
<ui:DeleteQueueItems
    QueueItems="[itemsToDelete]"
    xmlns:ui="clr-namespace:UiPath.Core.Activities;assembly=UiPath.System.Activities" />
```

## Notes

- Requires an active Orchestrator connection. The robot must be connected to Orchestrator at runtime.
- Which statuses can be deleted depends on the Orchestrator deployment. Automation Cloud deletes items in any status except Deleted (New, In Progress, Failed, Successful, Abandoned, Retried). Standalone Orchestrator, up to and including 2026.10, deletes the same statuses except In Progress, and skips In Progress items without an error. Orchestrator marks the deleted items **Deleted**. On both, items that are already deleted, or that changed in Orchestrator after they were retrieved, are skipped without an error.
- Use **Get Queue Items** to retrieve the collection of items to pass to this activity.
- The Orchestrator folder comes from each `QueueItem` in `QueueItems`; all items must share the same folder, or the activity throws before deleting any of them. A `FolderPath` left over from older XAML no longer selects the folder, but its expression is still evaluated before the activity runs — remove it.
