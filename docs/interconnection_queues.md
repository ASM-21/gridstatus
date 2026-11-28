---
file_format: mystnb
kernelspec:
  name: python3
---

# Interconnection Queues

Most ISOs support retrieving interconnection queues with the `get_interconnection_queue` method.

Each ISO reports slightly different fields for their queues, so a best effort was made to standardize column names. When a column couldn't be standardized, it is appended to the end of the returned dataframe.

Below you can see a preview of each ISO's interconnection queue

## NYISO

```{code-cell}
import gridstatus
nyiso = gridstatus.NYISO()
nyiso.get_interconnection_queue()
```

## CAISO
```{code-cell}
caiso = gridstatus.CAISO()
caiso.get_interconnection_queue()
```

## SPP
```{code-cell}
spp = gridstatus.SPP()
spp.get_interconnection_queue()
```


## Ercot
```{code-cell}

ercot = gridstatus.Ercot()
ercot.get_interconnection_queue()
```

## MISO
```{code-cell}

miso = gridstatus.MISO()
miso.get_interconnection_queue()
```

## ISONE
```{code-cell}

isone = gridstatus.ISONE()
isone.get_interconnection_queue()
```

## PJM

`gridstatus.PJM()` needs a PJM API key. Register for a free key at
[apiportal.pjm.com](https://apiportal.pjm.com/), then either set the `PJM_API_KEY`
environment variable or pass the key directly. This example is not run when these
docs are built, because the docs build has no key.

```{code-cell}
:tags: [skip-execution]

pjm = gridstatus.PJM(api_key="YOUR_PJM_API_KEY")  # or set PJM_API_KEY and call gridstatus.PJM()
pjm.get_interconnection_queue()
```