"""The fish tank: 24 places, 43 species, and no two visits the same."""

from .habitats import HABITATS, Habitat
from .species import SPECIES, Species
from .tank import Tank

__all__ = ["HABITATS", "SPECIES", "Habitat", "Species", "Tank"]
