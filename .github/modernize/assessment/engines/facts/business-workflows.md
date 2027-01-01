# Core Business Workflows

TuniSupply coordinates the allocation of subsidized goods to neighborhood shops, from a shop's request through wholesale approval and delivery. It also tracks supplier receipts, stock, and inspection reports so users can monitor supply and operational issues.

## Domain Entities

| Entity | Service / Bounded Context | Description | Key Relationships |
|---|---|---|---|
| User and Profile | Accounts | A person using the site and their business role. | A merchant owns shops; a wholesaler processes requests; administrators manage accounts. |
| ZoneGeographique | Demand and Logistics | A geographic area used to group shops and plan deliveries. | A shop belongs to a zone; accepted requests in a zone can be batched together. |
| Commerce | Demand and Shop Stock | A shop (hanout) receiving goods and maintaining its local stock. | Owned by a merchant, located in a zone, and referenced by requests, stock records, and inspection reports. |
| Produit | Demand | A subsidized product that can be requested by shops. | Appears on request lines and in each shop's stock. |
| DemandeAllocation and LigneDemande | Demand | A shop's request and its requested and approved product quantities. | Belongs to a shop and merchant; accepted requests can be assigned to a logistics operation. |
| Fournisseur and Livraison | Supplier Management | A supplier and its delivery history, including timeliness and conformity. | A received delivery can link the supplier to a resource lot at a distribution center. |
| CentreDistribution and RessourceSubventionnee | Distribution Resources | A distribution center and its available subsidized product lots. | A lot belongs to a center, can be linked to a supplier delivery, and can be reserved by operations. |
| OperationLogistique and OperationRessource | Logistics | A delivery operation and the quantities reserved from each resource lot. | An operation serves zones and shop requests; its allocations reserve and later consume center stock. |
| Stock and VenteStock | Shop Stock | The on-hand quantity of a product at a specific shop and its recorded sales. | A stock belongs to a shop and product; confirmed request deliveries increase it, while recorded sales decrease it and retain a timestamped quantity. |
| SignalementAnomalie, PhotoSignalement, CommentaireSignalement, and HistoriqueStatut | Inspection and Oversight | An inspection report, its evidence, discussion, and status history. | A report may target a shop and thereby inherit its zone; reports can be grouped into an alert. |
| Alerte | Inspection and Oversight | A zone-level summary of related reports and their urgency. | Groups reports from a zone and is recalculated when reports are added or changed. |
| Product and StockMovement | Internal Inventory | A separate product catalogue with quantities and an audit trail of stock movements. | Movements change the product's quantity and retain before/after balances. This is distinct from shop stock and distribution-center lots. |

## Service-to-Domain Mapping

The application is a modular Django application, not a set of independently deployed services. Its modules exchange data through internal APIs and shared relational data.

| Service / Module | Domain Context | Owned Entities | External Dependencies |
|---|---|---|---|
| `comptes` | Accounts and Access | User profiles and roles | Django session authentication; other modules use the current user's role. |
| `demandes` | Demand and Shop Directory | Shops, geographic zones, subsidized products, requests, request lines | Reads user roles; invokes logistics batching; updates shop stock on confirmed delivery. |
| `fournisseurs` | Supplier Management | Suppliers and delivery history | Creates a linked resource lot in `ressources` when a receipt is recorded. |
| `ressources` | Distribution Resources | Distribution centers and resource lots | Reads supplier provenance and active logistics reservations. |
| `logistique` | Delivery Planning and Execution | Logistics operations and per-lot allocations | Reads accepted requests, zones, logisticians, centers, and resource availability. |
| `stocks` | Shop Stock | Shop/product balances and sales history | Uses shops and products from `demandes`; receives quantities when a merchant confirms delivery and records sales against a shop's balance. |
| `inventory` | Internal Inventory | Product catalogue and stock movements | Maintains its own product quantities; it is not the shop-stock or center-resource ledger. |
| `anomalies` | Inspection and Oversight | Reports, photos, comments, status history, and alerts | Uses shops and zones from `demandes`; the dashboard reads report and alert summaries. |
| `dashboard` | Operational Overview | No separate business aggregate | Combines request, shop, report, and alert data; merchants receive a personal view. |
| Frontend | User Workflows | No authoritative business data | Calls the Django APIs and presents flows according to the signed-in role. |

## Primary Workflows

### Workflow 1: Accounts and Role-Based Use

1. A user signs in with a username or email and receives an authenticated session. Self-service registration is limited to merchant and wholesaler roles.
2. An administrator manages accounts and can assign operational roles such as inspector or logistician.
3. Merchants work with their own shops and requests. Wholesalers process requests. Administrators can manage accounts and perform administrative actions.
4. The dashboard aggregates operational indicators. A merchant sees data scoped to their shops; other roles see the broader view.

### Workflow 2: Shop Demand Through Delivery

1. A merchant submits a request for a shop they own, including product lines and requested quantities. A pending request can be edited while it remains pending.
2. A wholesaler or administrator can accept a request directly; this action approves the full requested quantities. When pending needs must share limited resources, they can first preview `GET /api/affectation-stocks/` and apply the proposal with `POST /api/affectation-stocks/`. The proposal uses conforming, unexpired resource lots after active operation reservations, allocates scarce quantities proportionally per product, and gives cent-level remainders to higher-legitimacy and older requests. Applying it accepts requests with a positive allocation and records their approved quantities. The proposal does not itself reserve specific lots.
3. After acceptance, the system immediately creates or fills a planned operation with accepted, unassigned requests from the same zone. It can contain fewer than three requests while waiting for more accepted requests.
4. The operation page shows its linked requests and progress toward the three-request minimum. The operation cannot start until at least three requests are linked. The batch planner does not choose a logistician, center, route, or resource lots; logistics staff prepare those details in the operation form. Accepted requests can also be selected for a manually planned operation.
5. To start, the operation must have at least three linked requests, a logistician, and a departure center. Its selected lots must belong to that center, be usable, have enough unreserved quantity, and cover the requested product quantities. A request cannot be assigned to another active or completed operation.
6. Once started, each merchant confirms receipt for their own shop. Each confirmation marks that request as delivered and adds its approved quantities to that shop's stock.
7. After the last linked shop confirms, the operation completes automatically and its reserved quantities are deducted from the distribution-center lots. If final stock consumption fails, that final confirmation is rolled back.
8. A planned operation can be edited or canceled. Cancellation releases its reservations. An in-progress operation cannot be canceled, and it cannot be completed while linked shops still have unconfirmed deliveries.

The demand API is entered through `POST /api/demandes/`; request status changes use the request's status action.

### Workflow 3: Supplier Receipt to Usable Resource Lot

1. A user opens a supplier's delivery history and records a receipt by selecting a distribution center, lot identifier, resource type, quantity, unit price, expiry date, expected date, actual receipt date, and conformity result.
2. The system creates both the delivery-history record and its linked resource lot. It calculates punctuality by comparing actual and expected dates.
3. A conforming, unexpired lot can be considered for an operation. Nonconforming or expired lots remain visible for traceability but cannot be reserved.
4. Supplier reliability is the share of recorded deliveries that are both conforming and on time. Suspended, inactive, or archived suppliers cannot record a new receipt; suppliers under surveillance can.
5. The resource list and operation form display supplier provenance for linked lots. Lots added directly through resource management may have no supplier history.

The receipt workflow starts at `POST /api/fournisseurs/{id}/livraisons/`.

### Workflow 4: Stock Monitoring

- **Shop stock:** Merchants manage stock for their own shops; inspectors can inspect it read-only and administrators can manage it. A delivered request increases the corresponding shop/product balance. Merchants and administrators can record a sale through `POST /api/stocks/{id}/vente/`; the sale history entry and balance decrease are saved together, and a sale cannot exceed the available balance. The stock API calculates mean daily sales over the trailing 30 days and estimates days to depletion as current quantity divided by that mean. If no sales were recorded during that period, the coverage estimate is unavailable. A stock entry is considered critical when its quantity is at or below its configured threshold.
- **Internal inventory:** Users can maintain a separate product catalogue, set a minimum stock level, and record incoming, outgoing, or adjustment movements. Outgoing movements cannot reduce the balance below zero; archived products cannot receive new movements.
- These are separate ledgers: internal inventory movements do not create distribution-center lots or shop-stock entries.

### Workflow 5: Inspection Reports and Zone Alerts

1. An authenticated user submits a report about an issue such as excessive storage, abusive pricing, or expired goods, optionally linking it to a shop.
2. If the report has a shop, its zone is used to attach it to a recent alert for that zone or create a new alert. Reports without a shop do not produce a zone alert.
3. An administrator or inspector can move a report through its treatment statuses. Rejecting a report requires a reason, and changes are recorded in its history.
4. Users can review evidence and comments according to the report's permissions. Related-report views group reports by shared alert, shop, or zone and can identify likely duplicates.

## Cross-Service Data Flows

- **Supplier to logistics:** `Fournisseur` → `Livraison` → `RessourceSubventionnee` → `OperationRessource` → `OperationLogistique`. Supplier identity is shown through the linked delivery; the operation itself does not store a supplier or shop-name field.
- **Demand to shop stock:** `DemandeAllocation` → accepted `LigneDemande` quantities → merchant receipt confirmation → `Stock` for the relevant `Commerce` and `Produit`.
- **Shop sales and coverage:** `VenteStock` → decrement the related `Stock` balance → the stock API aggregates sales from the trailing 30 days to return average daily sales and estimated days of coverage.
- **Resource availability to demand allocation:** Usable, unexpired `RessourceSubventionnee` quantities minus active `OperationRessource` reservations → per-product fair allocation across pending requests → approved `LigneDemande` quantities. Applying an allocation accepts requests but does not reserve lots; logistics must still assign resources to an operation.
- **Demand to logistics:** Accepted requests are grouped by `ZoneGeographique` and attached to an operation. The operation response resolves each request back to its shop for display.
- **Inspection to alerts and dashboard:** A report's shop determines its zone; reports are grouped into `Alerte` records. The dashboard reads request, shop, report, and alert data and scopes the merchant's view.
- **Integration style:** These flows are synchronous operations within one Django application and shared database. No message broker, remote-service fallback, or circuit-breaker behavior is present. Validation or persistence failures are returned to the calling workflow rather than handled by a remote fallback.

## Business Workflow Sequence

<!-- mermaid-checked: every participant uses `participant Id as "Label"`, no \n in aliases/messages/notes, every alt/opt/loop closed by end, no `:` inside any alias -->
```mermaid
sequenceDiagram
    participant Shop as "Shop Owner"
    participant UI as "TuniSupply Website"
    participant ReceivingStaff as "Receiving Staff"
    participant SupplierAPI as "Supplier Workflow"
    participant ResourceStock as "Distribution Center Stock"
    participant Wholesaler as "Wholesaler"
    participant DemandAPI as "Demand Workflow"
    participant Planner as "Batch Planner"
    participant Dispatcher as "Logistics Staff"
    participant Operation as "Logistics Operation"
    participant ShopStock as "Shop Stock"

    opt A supplier receipt is recorded
        ReceivingStaff->>UI: Enter receipt and quality result
        UI->>SupplierAPI: Submit receipt for a supplier
        SupplierAPI->>ResourceStock: Save linked delivery and resource lot
        ResourceStock-->>SupplierAPI: Lot and supplier provenance recorded
        SupplierAPI-->>UI: Receipt result
        UI-->>ReceivingStaff: Show delivery and lot details
    end

    Shop->>UI: Request products for an owned shop
    UI->>DemandAPI: Submit product lines
    DemandAPI-->>UI: Request is pending
    alt Full-quantity approval
        Wholesaler->>UI: Accept the request
        UI->>DemandAPI: Approve the full requested quantities
    else Fair allocation of limited resources
        Wholesaler->>UI: Preview and apply stock allocation
        UI->>DemandAPI: Request allocation for pending needs
        DemandAPI->>ResourceStock: Calculate usable unreserved quantities
        ResourceStock-->>DemandAPI: Return available quantities by product
        DemandAPI->>DemandAPI: Allocate proportionally and rank rounding remainders
        DemandAPI-->>UI: Show approved quantities and shortages
        Wholesaler->>UI: Confirm the proposed allocation
        UI->>DemandAPI: Apply approved quantities to requests
    end
    DemandAPI-->>UI: Return accepted request and approved quantities
    DemandAPI->>Planner: Evaluate accepted unassigned requests by zone
    Planner->>Operation: Add request to an incomplete zone batch or create one
    alt At least three requests linked
        Operation-->>Dispatcher: Show batch and allow logistics preparation
    else Fewer than three requests linked
        Operation-->>Dispatcher: Show progress and requests still needed
        Note over Operation: Starting is blocked until three requests are linked
    end

    Dispatcher->>UI: Assign center, logistician, route, lots and quantities
    UI->>Operation: Save operation and selected requests
    Operation->>ResourceStock: Reserve selected lot quantities
    alt Lots are usable and cover the requests
        ResourceStock-->>Operation: Reservation accepted
        Operation-->>Dispatcher: Operation is ready to start
        Dispatcher->>Operation: Start operation
        loop Each assigned shop
            Shop->>UI: Confirm receipt while operation is running
            UI->>DemandAPI: Mark this shop request delivered
            DemandAPI->>ShopStock: Add approved quantities
            ShopStock-->>DemandAPI: Shop stock updated
        end
        alt Every assigned shop confirmed
            DemandAPI->>Operation: Complete operation automatically
            Operation->>ResourceStock: Consume reserved quantities
            ResourceStock-->>Operation: Center stock reduced
            Operation-->>Dispatcher: Operation completed
        else Some shops have not confirmed
            Operation-->>Dispatcher: Operation remains in progress
        end
    else A lot is invalid or stock coverage is insufficient
        ResourceStock-->>Operation: Reservation rejected
        Operation-->>Dispatcher: Correct the lot selection or quantities
    end

    opt A shop records a sale
        Shop->>UI: Enter product and sold quantity
        UI->>ShopStock: Submit sale for the shop stock entry
        ShopStock->>ShopStock: Save sale and reduce balance atomically
        ShopStock-->>UI: Return updated balance and 30-day coverage
        UI-->>Shop: Show estimated days before depletion
    end
```

## Business Rules & Decision Logic

### Validation and Decisions

- A merchant can create a request only for a shop they own. Requests can be edited only while pending.
- Direct wholesaler/admin acceptance sets approved quantities to the full requested quantities. The stock-allocation endpoint instead prorates insufficient per-product supply across pending requests; score and request age prioritize residual rounding units. Applying the allocation accepts requests with positive approved quantities. The preview is not a stock reservation: logistics still has to assign usable resource lots to an operation. The request model includes a refused status, but the current request status action does not expose a refusal action.
- Batching immediately creates or fills a planned operation with unassigned accepted requests from the same zone. An operation cannot start with fewer than three linked requests. The batch planner is also available through a management command.
- Operations can only reserve lots from their selected departure center. Lots must be conforming, unexpired, and available after existing reservations. Allocated quantities must cover each linked product quantity; matching currently uses the product name and resource-type text.
- Planned operations can be edited or canceled. Starting requires at least three linked requests, a logistician, center, complete lot allocations, valid stock, and enough quantity for all linked requests.
- A merchant can confirm only an accepted request for their shop, and only while its linked operation is running. Confirmations are processed once; after all linked requests are delivered, the operation consumes its allocated lot quantities and becomes complete.
- Supplier punctuality is `actual receipt date <= expected date`; the reliability score counts deliveries that are both punctual and conforming. Suspended, inactive, or archived suppliers cannot register new receipts.
- Shop stock and internal inventory are separate. Shop stock increases on merchant receipt confirmation and decreases when a sale is recorded; its average sales rate uses the last 30 days of `VenteStock` records. Internal inventory changes through its own movement workflow.
- Alert urgency is based on reports grouped in a zone: one is low, two medium, three or four high, and five or more critical. A report about expired products raises urgency to at least high.

### State and Transaction Boundaries

- **Request:** pending → accepted → delivered; pending requests may be canceled. A refused state exists in the model but is not exposed by the current status action.
- **Operation:** planned → in progress → completed, or planned → canceled. A planned operation is the only editable/cancelable state.
- **Report:** new → in progress → resolved or rejected; rejection requires a note and status changes are recorded in history.
- Supplier receipt creation stores the receipt and resource lot together. Request confirmation updates shop stock and, on the last delivery, attempts operation completion and resource consumption in the same transaction. A failure during the final consumption rolls back that final confirmation.
- Operation creation and updates validate and store lot allocations transactionally. Canceling a planned operation changes its status, which removes its quantities from active reservations.

### Authorization and Current Boundaries

- Account management is administrator-only; self-service registration is limited to merchants and wholesalers. Request APIs enforce authentication and merchant ownership. Shop-stock APIs apply role and shop-ownership checks; inspection-report APIs require authentication and restrict report changes by author/administrator.
- The logistics, resource, and supplier viewsets do not currently enforce an explicit authenticated role at the API layer (the logistics and resource viewsets explicitly allow anonymous access). The website's intended operational roles should therefore not be treated as backend authorization for those modules.
- Alert and dashboard information is aggregated from the shared application data; there are no separate service-to-service fallback paths.
